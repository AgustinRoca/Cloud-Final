"""image_service on an in-memory SQLite database"""
import pytest

from conftest import IMAGES
from helpers import image_service, make_db


def test_face(image_client):
    response = image_client.get('/face?id=2')

    assert response.status_code == 200
    assert response.get_json() == {'img_bytes': IMAGES[1]}


def test_unknown_face(image_client):
    response = image_client.get('/face?id=9')

    assert response.status_code == 404
    assert response.get_json() == {'status': 404, 'message': 'There is no image with ID 9'}


def test_faces_in_range(image_client):
    response = image_client.get('/faces?id1=2&id2=5')

    assert response.status_code == 200
    assert response.get_json() == {'imgs_bytes': IMAGES[1:], 'ids': [2, 3]}


def test_empty_range(image_client):
    response = image_client.get('/faces?id1=5&id2=9')

    assert response.get_json() == {'imgs_bytes': [], 'ids': []}


@pytest.mark.parametrize('url, message', [
    ('/face', 'Missing id'),
    ('/face?id=x', 'id must be an integer'),
    ('/faces?id1=1', 'Missing id2'),
    ('/faces?id1=1.5&id2=3', 'id1 must be an integer'),
])
def test_bad_parameters(image_client, url, message):
    response = image_client.get(url)

    assert response.status_code == 400
    assert response.get_json() == {'status': 400, 'message': message}


def test_save(image_client):
    response = image_client.post('/save', data={'img': 'img-4'})

    assert response.status_code == 200
    assert response.get_json() == {'id': 4}
    assert image_client.get('/face?id=4').get_json() == {'img_bytes': 'img-4'}


def test_save_without_image(image_client):
    response = image_client.post('/save', data={})

    assert response.status_code == 400
    assert response.get_json()['message'] == 'Missing img'


def test_database_errors_are_500(image_client, monkeypatch):
    image_client.get('/face?id=1')  # runs init_db
    monkeypatch.setattr(image_service, 'db_read', make_db([], table=False))

    response = image_client.get('/face?id=1')

    assert response.status_code == 500
    assert response.get_json()['message'] == 'Issue when getting image'
