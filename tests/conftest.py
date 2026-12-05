import pytest

from helpers import CPU_MOCK_DIR, FakeBroker, cpu_mock, gpu_service, image_service, make_db, mock_functions

IMAGES = ['img-1', 'img-2', 'img-3']


@pytest.fixture
def broker(monkeypatch):
    broker = FakeBroker()
    monkeypatch.setattr(gpu_service, 'pub', broker)
    monkeypatch.setattr(gpu_service.pubsub_v1, 'SubscriberClient', lambda: broker)
    monkeypatch.setattr(gpu_service, 'RESPONSE_TIMEOUT', 1)
    monkeypatch.setattr(gpu_service, 'POLL_INTERVAL', 0.01)
    return broker


@pytest.fixture
def worker(broker, monkeypatch):
    """The CPU mock, answering every task published to the broker"""
    monkeypatch.chdir(CPU_MOCK_DIR)  # it reads its sample faces from ./input_images
    monkeypatch.setattr(mock_functions, 'sleep', lambda seconds: None)
    monkeypatch.setattr(cpu_mock, 'db_read', make_db(IMAGES))
    broker.worker = lambda message: cpu_mock.callback(message, broker)
    return broker


@pytest.fixture
def gpu_client(broker):
    return gpu_service.app.test_client()


@pytest.fixture
def image_db(monkeypatch):
    db = make_db(IMAGES)
    monkeypatch.setattr(image_service, 'init_connection_pool', lambda: db)
    monkeypatch.setattr(image_service, 'init_connection_pool_replica', lambda: db)
    # So that init_db runs again, with this database
    monkeypatch.setattr(image_service.app, '_got_first_request', False)
    return db


@pytest.fixture
def image_client(image_db):
    return image_service.app.test_client()
