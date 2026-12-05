"""Loads the three Python services side by side and fakes what they talk to, so the tests need no Google Cloud project.

The services import modules with the same names from their own directories (main, connect), so each one is loaded
with its directory first on the path and those names cleared from the module cache before and after."""
import importlib
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import sqlalchemy
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[1]
CPU_MOCK_DIR = ROOT / 'gpu_mig' / 'cpu_mock'
LOCAL_MODULES = ['main', 'connect', 'mock_functions', 'compute_engine_poll']

# Neither has to exist: the Pub/Sub clients and the database pools don't connect until they are used
os.environ.setdefault('PUBSUB_EMULATOR_HOST', 'localhost:8085')
os.environ.setdefault('DB_PASS', 'test')


def load(directory, *modules):
    path = str(ROOT / directory)
    for name in LOCAL_MODULES:
        sys.modules.pop(name, None)
    sys.path.insert(0, path)
    try:
        return [importlib.import_module(module) for module in modules]
    finally:
        sys.path.remove(path)
        for name in LOCAL_MODULES:
            sys.modules.pop(name, None)


gpu_service, = load('cloud_runs/gpu_service', 'main')
image_service, = load('cloud_runs/image_service', 'main')
cpu_mock, mock_functions = load('gpu_mig/cpu_mock', 'compute_engine_poll', 'mock_functions')


def make_db(images, table=True):
    """An in-memory SQLite database with the gen_images table, standing in for Cloud SQL"""
    engine = sqlalchemy.create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    if table:
        with engine.begin() as conn:
            conn.execute(sqlalchemy.text(
                'CREATE TABLE gen_images (imgID INTEGER PRIMARY KEY AUTOINCREMENT, img TEXT)'))
            for img in images:
                conn.execute(sqlalchemy.text('INSERT INTO gen_images (img) VALUES (:img)'), img=img)
    return engine


class FakeMessage:
    """A Pub/Sub message, with what both sides read from it"""

    def __init__(self, broker, data, message_id, attributes, publish_time):
        self.broker = broker
        self.data = data
        self.message_id = message_id
        self.attributes = attributes
        self.publish_time = publish_time

    def ack(self):
        self.broker.events.append(('task acked', self.message_id))


class FakeBroker:
    """The 'task' topic, and the 'task_response' topic with its subscription.

    Publishing a task hands it to `worker`, as the GPU instances would. Pulled answers stay leased, and so hidden from
    other pulls, until they are acked or given back."""

    def __init__(self):
        self.tasks = []
        self.responses = []
        self.events = []
        self.nacked = []
        self.worker = None
        self.next_id = 0

    def publish(self, topic, data, **attributes):
        self.next_id += 1
        message = FakeMessage(self, data, f'm{self.next_id}', attributes, datetime.now(timezone.utc))
        if topic == 'projects/innocenceprojectcloud/topics/task':
            self.tasks.append(message)
            if self.worker is not None:
                self.worker(message)
        elif topic == 'projects/innocenceprojectcloud/topics/task_response':
            self.events.append(('answer published', attributes.get('id')))
            self.add_response(message)
        else:
            raise AssertionError(f'unknown topic {topic}')
        return SimpleNamespace(result=lambda: message.message_id)

    def add_response(self, message):
        self.responses.append({'message': message, 'ack_id': f'ack-{message.message_id}', 'leased': False})

    def answer(self, request_id, body, publish_time=None):
        """Publishes an answer directly, as if a worker had answered request_id"""
        self.next_id += 1
        message = FakeMessage(self, body.encode('utf-8'), f'm{self.next_id}', {'id': request_id},
                              publish_time or datetime.now(timezone.utc))
        self.add_response(message)
        return f'ack-{message.message_id}'

    # The subscriber client's calls

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def pull(self, request, retry=None, timeout=None):
        assert request['subscription'] == 'projects/innocenceprojectcloud/subscriptions/task_response-sub'
        batch = [r for r in self.responses if not r['leased']][:request['max_messages']]
        for response in batch:
            response['leased'] = True
        return SimpleNamespace(received_messages=[
            SimpleNamespace(message=r['message'], ack_id=r['ack_id']) for r in batch])

    def acknowledge(self, request):
        self.events.extend(('answer acked', ack_id) for ack_id in request['ack_ids'])
        self.responses = [r for r in self.responses if r['ack_id'] not in request['ack_ids']]

    def modify_ack_deadline(self, request):
        assert request['ack_deadline_seconds'] == 0
        for response in self.responses:
            if response['ack_id'] in request['ack_ids']:
                response['leased'] = False
                self.nacked.append(response['ack_id'])

    def acked(self, ack_id):
        return ('answer acked', ack_id) in self.events
