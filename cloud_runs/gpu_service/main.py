import json
import math
import os
from datetime import datetime, timezone
from time import monotonic, sleep

from flask import Flask, request, jsonify
from flask_cors import CORS
from google.api_core import exceptions, retry
from google.cloud import pubsub_v1

app = Flask(__name__)
app.config['JSONIFY_PRETTYPRINT_REGULAR'] = False

CORS(app)

pub = pubsub_v1.PublisherClient()
topic_path = 'projects/innocenceprojectcloud/topics/task'

subscription_path = 'projects/innocenceprojectcloud/subscriptions/task_response-sub'

# How long a request waits for the GPU instances' answer, in seconds. It must be shorter than Cloud Run's request
# timeout (300 s unless the service is deployed with --timeout), so that the client gets a 504 instead of a cut
# connection and the thread doesn't keep waiting after the request is gone
RESPONSE_TIMEOUT = float(os.environ.get('RESPONSE_TIMEOUT', '290'))
# Longest a single pull may take, and pause between pulls that didn't bring this request's answer
PULL_TIMEOUT = 10
POLL_INTERVAL = 1
NUM_MESSAGES = 3

# Facial features, in the order the GPU instances read them from a 'features' task. Each one comes in the form as
# '<feature>Amount'
FEATURES = ['age', 'eyeDistance', 'eyeEyebrowDistance', 'eyeRatio', 'eyesOpen', 'gender', 'lipRatio', 'mouthOpen',
            'mouthRatio', 'noseMouthDistance', 'noseRatio', 'noseTip', 'pitch', 'roll', 'smile', 'yaw']


class InvalidRequest(Exception):
    """A missing or malformed form field"""


@app.errorhandler(InvalidRequest)
def invalid_request(error):
    return make_error(400, str(error))


def make_error(status_code, message):
    response = jsonify({
        'status': status_code,
        'message': message
    })
    response.status_code = status_code
    return response


def form_int(name, default=None, minimum=None):
    value = request.form.get(name, '')
    if value == '':
        if default is None:
            raise InvalidRequest(f'Missing {name}')
        return default
    try:
        number = int(value)
    except ValueError:
        raise InvalidRequest(f'{name} must be an integer')
    if minimum is not None and number < minimum:
        raise InvalidRequest(f'{name} must be at least {minimum}')
    return number


def form_float(name):
    """An optional number: an empty or missing field counts as 0"""
    value = request.form.get(name, '')
    if value == '':
        return 0.0
    try:
        number = float(value)
    except ValueError:
        raise InvalidRequest(f'{name} must be a number')
    if not math.isfinite(number):
        raise InvalidRequest(f'{name} must be a finite number')
    return number


@app.route('/hello')
def home():
    return jsonify({'msg': 'hello! :)'})


@app.route('/faces', methods=['POST'])
def generateFaces():
    amount = form_int('amount', default=1, minimum=1)
    return run_task(f'faces;{amount}')


@app.route('/transition', methods=['POST'])
def generateTransition():
    id1 = form_int('id1')
    id2 = form_int('id2')
    amount = form_int('amount', minimum=1)
    return run_task(f'transition;{id1};{id2};{amount}')


@app.route('/latentspace', methods=['POST'])
def image_to_latent_space():
    base64str = request.form.get('file', '')
    if base64str == '':
        raise InvalidRequest('Missing file')
    return run_task(f'latentspace;{base64str}')


@app.route('/features', methods=['POST'])
def change_features():
    id = form_int('id')
    amounts = [form_float(f'{feature}Amount') for feature in FEATURES]
    return run_task(';'.join(['features', str(id)] + [str(amount) for amount in amounts]))


@app.route('/interchange', methods=['POST'])
def mix_styles():
    id1 = form_int('id1')
    id2 = form_int('id2')
    return run_task(f'interchange;{id1};{id2}')


def run_task(data):
    """Publishes a task for the GPU instances and answers with their reply"""
    future = pub.publish(topic_path, data.encode('utf-8'))
    message_id = str(future.result())
    print(f'Message {message_id} published for GCE to process')

    return get_response_message(message_id)


def get_response_message(message_id):
    deadline = monotonic() + RESPONSE_TIMEOUT

    # Wrap the subscriber in a 'with' block to automatically call close() to
    # close the underlying gRPC channel when done.
    with pubsub_v1.SubscriberClient() as subscriber:
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                print(f'No answer to message {message_id} after {RESPONSE_TIMEOUT:.0f} s')
                return make_error(504, 'The image generator did not answer in time')

            wait = min(remaining, PULL_TIMEOUT)
            try:
                response = subscriber.pull(
                    request={'subscription': subscription_path, 'max_messages': NUM_MESSAGES},
                    retry=retry.Retry(deadline=wait),
                    timeout=wait,
                )
            except (exceptions.DeadlineExceeded, exceptions.RetryError):
                continue

            answer = None
            ack_ids = []
            nack_ids = []
            for received_message in response.received_messages:
                message = received_message.message
                if message.attributes.get('id') == message_id:
                    print(f'Received the answer to message {message_id}')
                    answer = message.data
                    ack_ids.append(received_message.ack_id)
                elif is_abandoned(message):
                    # Its request already timed out, so nobody will take it
                    ack_ids.append(received_message.ack_id)
                else:
                    # Another request's answer: give it back now instead of hiding it until its ack deadline
                    nack_ids.append(received_message.ack_id)

            if ack_ids:
                subscriber.acknowledge(request={'subscription': subscription_path, 'ack_ids': ack_ids})
            if nack_ids:
                subscriber.modify_ack_deadline(
                    request={'subscription': subscription_path, 'ack_ids': nack_ids, 'ack_deadline_seconds': 0}
                )
            if answer is not None:
                return answer_to_response(answer)

            sleep(max(0, min(POLL_INTERVAL, deadline - monotonic())))


def is_abandoned(message):
    age = datetime.now(timezone.utc) - message.publish_time
    return age.total_seconds() > RESPONSE_TIMEOUT + PULL_TIMEOUT


def answer_to_response(data):
    answer = json.loads(data.decode('utf-8'))
    if 'error' in answer:
        status = answer['error'] if isinstance(answer['error'], int) else 500
        return make_error(status, answer.get('message', 'The image generator failed'))
    return jsonify(answer)
