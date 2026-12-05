from google.cloud import pubsub_v1
from concurrent.futures import TimeoutError
import json

from mock_functions import *

TASK_SUBSCRIPTION = 'projects/innocenceprojectcloud/subscriptions/task-sub'
RESPONSE_TOPIC = 'projects/innocenceprojectcloud/topics/task_response'

# Facial features, in the order gpu_service sends them in a 'features' task
FEATURES = ['age', 'eye_distance', 'eye_eyebrow_distance', 'eye_ratio', 'eyes_open', 'gender', 'lip_ratio',
            'mouth_open', 'mouth_ratio', 'nose_mouth_distance', 'nose_ratio', 'nose_tip', 'pitch', 'roll', 'smile', 'yaw']

db_read = init_connection_pool_replica()


class InvalidTask(Exception):
    """A task with an unknown name or malformed arguments"""


def main():
    sub = pubsub_v1.SubscriberClient()
    pub = pubsub_v1.PublisherClient()

    flow_control = pubsub_v1.types.FlowControl(max_messages=1)
    streaming_pull_future = sub.subscribe(TASK_SUBSCRIPTION, callback=lambda message: callback(message, pub),
                                          flow_control=flow_control)
    print('Subscribed')
    with sub:
        try:
            streaming_pull_future.result()
        except TimeoutError:
            streaming_pull_future.cancel()
            streaming_pull_future.result()


def callback(message, pub):
    data = message.data.decode('utf-8')
    print(f'Task {message.message_id}: {data[:80]}')
    try:
        response = handle(data)
    except ImageNotFound as e:
        response = {'error': 404, 'message': str(e)}
    except InvalidTask as e:
        response = {'error': 400, 'message': str(e)}
    except Exception as e:
        # Answer anyway: gpu_service is waiting for this reply
        print(f'Task {message.message_id} failed: {e!r}')
        response = {'error': 500, 'message': 'The image generator failed'}

    future = pub.publish(RESPONSE_TOPIC, json.dumps(response).encode('utf-8'), id=message.message_id)
    future.result()
    # Ack only once the answer is out: if this process dies before, Pub/Sub delivers the task again
    message.ack()


def handle(data):
    """Runs a task and returns the answer for gpu_service"""
    name, *args = data.split(';')
    if name == 'faces':
        amount, = parse(args, int)
        imgs_bytes, zs = generate_random_faces(amount)
        return {'imgs_bytes': imgs_bytes, 'zs': zs}
    if name == 'transition':
        id1, id2, amount = parse(args, int, int, int)
        imgs_bytes, zs = generate_transition(db_read, id1, id2, amount)
        return {'imgs_bytes': imgs_bytes, 'zs': zs}
    if name == 'latentspace':
        base64str, = parse(args, str)
        img_bytes, z = base64_to_latent(base64str)
        return {'img_bytes': img_bytes, 'z': z}
    if name == 'features':
        id, *amounts = parse(args, int, *[float] * len(FEATURES))
        img_bytes, z = change_features(db_read, id, dict(zip(FEATURES, amounts)))
        return {'img_bytes': img_bytes, 'z': z}
    if name == 'interchange':
        id1, id2 = parse(args, int, int)
        imgs_bytes, zs = mix_styles(db_read, id1, id2)
        return {'imgs_bytes': imgs_bytes, 'zs': zs}
    raise InvalidTask(f'Unknown task {name!r}')


def parse(args, *types):
    """Converts a task's arguments to the given types"""
    if len(args) != len(types):
        raise InvalidTask(f'Expected {len(types)} arguments, got {len(args)}')
    try:
        return [convert(arg) for convert, arg in zip(types, args)]
    except ValueError:
        raise InvalidTask(f'Invalid arguments: {";".join(args)[:80]}')


if __name__ == "__main__":
    main()
