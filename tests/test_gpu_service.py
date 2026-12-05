"""gpu_service and the CPU mock, talking through a fake Pub/Sub"""
import json
import time
from datetime import datetime, timedelta, timezone

import pytest

from conftest import IMAGES
from helpers import cpu_mock, gpu_service


def test_features_reach_the_worker_in_order(gpu_client, worker, monkeypatch):
    received = {}

    def change_features(db, id, features):
        received.update(id=id, features=features)
        return 'new-face', id

    monkeypatch.setattr(cpu_mock, 'change_features', change_features)
    form = {f'{feature}Amount': str(i) for i, feature in enumerate(gpu_service.FEATURES, 1)}
    response = gpu_client.post('/features', data={'id': '2', **form})

    assert response.status_code == 200
    assert response.get_json() == {'img_bytes': 'new-face', 'z': 2}
    assert received['id'] == 2
    assert received['features'] == {feature: float(i) for i, feature in enumerate(cpu_mock.FEATURES, 1)}


def test_empty_features_count_as_zero(gpu_client, worker):
    form = {f'{feature}Amount': '' for feature in gpu_service.FEATURES}
    response = gpu_client.post('/features', data={'id': '3', **form})

    assert response.status_code == 200
    assert response.get_json() == {'img_bytes': IMAGES[2], 'z': 3}
    assert worker.tasks[0].data.decode() == 'features;3' + ';0.0' * 16


@pytest.mark.parametrize('route, form, message', [
    ('/faces', {'amount': 'abc'}, 'amount must be an integer'),
    ('/faces', {'amount': '0'}, 'amount must be at least 1'),
    ('/transition', {'id1': '1', 'id2': '2'}, 'Missing amount'),
    ('/transition', {'id1': '1', 'id2': '2', 'amount': '-3'}, 'amount must be at least 1'),
    ('/features', {'ageAmount': '1'}, 'Missing id'),
    ('/features', {'id': '1', 'smileAmount': 'x'}, 'smileAmount must be a number'),
    ('/features', {'id': '1', 'yawAmount': 'nan'}, 'yawAmount must be a finite number'),
    ('/interchange', {'id1': 'a', 'id2': '2'}, 'id1 must be an integer'),
    ('/latentspace', {}, 'Missing file'),
])
def test_invalid_forms_are_rejected_before_publishing(gpu_client, broker, route, form, message):
    response = gpu_client.post(route, data=form)

    assert response.status_code == 400
    assert response.get_json() == {'status': 400, 'message': message}
    assert broker.tasks == []


def test_faces(gpu_client, worker):
    response = gpu_client.post('/faces', data={'amount': '3'})

    assert response.status_code == 200
    body = response.get_json()
    assert len(body['imgs_bytes']) == len(body['zs']) == 3


def test_faces_amount_defaults_to_one(gpu_client, worker):
    response = gpu_client.post('/faces', data={})

    assert response.status_code == 200
    assert worker.tasks[0].data.decode() == 'faces;1'
    assert len(response.get_json()['imgs_bytes']) == 1


def test_transition(gpu_client, worker):
    response = gpu_client.post('/transition', data={'id1': '1', 'id2': '3', 'amount': '3'})

    assert response.status_code == 200
    imgs_bytes = response.get_json()['imgs_bytes']
    assert len(imgs_bytes) == 4
    assert (imgs_bytes[0], imgs_bytes[-1]) == (IMAGES[0], IMAGES[2])


def test_interchange_and_latentspace(gpu_client, worker):
    response = gpu_client.post('/interchange', data={'id1': '2', 'id2': '1'})
    assert response.get_json() == {'imgs_bytes': [IMAGES[1], IMAGES[0]], 'zs': [2, 1]}

    response = gpu_client.post('/latentspace', data={'file': 'aGVsbG8='})
    assert response.get_json() == {'img_bytes': 'aGVsbG8=', 'z': 0}


def test_unknown_image(gpu_client, worker):
    response = gpu_client.post('/interchange', data={'id1': '1', 'id2': '99'})

    assert response.status_code == 404
    assert response.get_json()['message'] == 'There is no image with ID 99'


def test_a_failing_task_is_answered_and_then_acked(gpu_client, worker, monkeypatch):
    def broken(*args):
        raise RuntimeError('out of GPU memory')

    monkeypatch.setattr(cpu_mock, 'mix_styles', broken)
    response = gpu_client.post('/interchange', data={'id1': '1', 'id2': '2'})

    assert response.status_code == 500
    assert response.get_json()['message'] == 'The image generator failed'
    task_id = worker.tasks[0].message_id
    assert worker.events.index(('answer published', task_id)) < worker.events.index(('task acked', task_id))


def test_no_answer_times_out(gpu_client, broker):
    start = time.monotonic()
    response = gpu_client.post('/interchange', data={'id1': '1', 'id2': '2'})

    assert response.status_code == 504
    assert 1 <= time.monotonic() - start < 3


def test_other_requests_answers_are_given_back(gpu_client, worker):
    other = worker.answer('someone-else', json.dumps({'img_bytes': 'theirs', 'z': 0}))

    response = gpu_client.post('/interchange', data={'id1': '1', 'id2': '2'})

    assert response.status_code == 200
    assert other in worker.nacked
    assert not worker.acked(other)
    assert [r['ack_id'] for r in worker.responses if not r['leased']] == [other]


def test_abandoned_answers_are_dropped(gpu_client, worker):
    old = datetime.now(timezone.utc) - timedelta(hours=1)
    stale = worker.answer('timed-out-request', json.dumps({'img_bytes': 'late', 'z': 0}), publish_time=old)

    response = gpu_client.post('/interchange', data={'id1': '1', 'id2': '2'})

    assert response.status_code == 200
    assert worker.acked(stale)
    assert worker.responses == []


@pytest.mark.parametrize('task, message', [
    ('bogus;1', "Unknown task 'bogus'"),
    ('faces;one', 'Invalid arguments: one'),
    ('interchange;1', 'Expected 2 arguments, got 1'),
    ('features;1;2;3', 'Expected 17 arguments, got 3'),
])
def test_the_mock_rejects_malformed_tasks(worker, task, message):
    worker.publish('projects/innocenceprojectcloud/topics/task', task.encode())

    answer = json.loads(worker.responses[0]['message'].data)
    assert answer == {'error': 400, 'message': message}
    assert ('task acked', worker.tasks[0].message_id) in worker.events
