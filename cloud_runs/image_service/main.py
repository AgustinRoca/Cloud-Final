from connect import connect, connect_replica
from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlalchemy

app = Flask(__name__)
app.config['JSONIFY_PRETTYPRINT_REGULAR'] = False
CORS(app)

db = None
db_read = None

@app.before_first_request
def init_db():
    global db
    global db_read
    db = init_connection_pool()
    db_read = init_connection_pool_replica()


class InvalidRequest(Exception):
    """A missing or malformed parameter"""


@app.errorhandler(InvalidRequest)
def invalid_request(error):
    return make_error(400, str(error))


def arg_int(name):
    value = request.args.get(name, '')
    if value == '':
        raise InvalidRequest(f'Missing {name}')
    try:
        return int(value)
    except ValueError:
        raise InvalidRequest(f'{name} must be an integer')


@app.route('/faces')
def getFaces():
    id1 = arg_int('id1')
    id2 = arg_int('id2')
    return search_by_range_id(db_read, id1, id2)

@app.route('/face')
def getFace():
    id = arg_int('id')
    return search_by_id(db_read, id)

@app.route('/save', methods=['POST'])
def insert():
    img = request.form.get('img', '')
    if img == '':
        raise InvalidRequest('Missing img')
    return save_image(db, img)


def search_by_id(db: sqlalchemy.engine.base.Engine, id):
    stmt = sqlalchemy.text(
        "SELECT img from gen_images WHERE imgID = :id"
    )
    try:
        with db.connect() as conn:
            result = conn.execute(stmt, id=id)
            ans = result.fetchall()
    except Exception as e:
        print(e)
        return make_error(500, "Issue when getting image")
    if len(ans) == 0:
        return make_error(404, f"There is no image with ID {id}")
    return jsonify({'img_bytes': ans[0][0]})

def search_by_range_id(db: sqlalchemy.engine.base.Engine, start_id, end_id):
    stmt = sqlalchemy.text(
        "SELECT imgID, img from gen_images WHERE imgID >= :start_id AND imgID <= :end_id ORDER BY imgID"
    )
    try:
        with db.connect() as conn:
            result = conn.execute(stmt, start_id=start_id, end_id=end_id)
            ans = result.fetchall()
    except Exception as e:
        print(e)
        return make_error(500, "Issue when getting images")
    ids = [row[0] for row in ans]
    imgs_bytes = [row[1] for row in ans]
    print('Retrieved', len(imgs_bytes), 'images')
    return jsonify({'imgs_bytes': imgs_bytes, 'ids': ids})

def save_image(db: sqlalchemy.engine.base.Engine, b64str: str):
    stmt = sqlalchemy.text(
        "INSERT INTO gen_images (img) VALUES (:img) RETURNING imgID"
    )
    try:
        # The transaction commits after the new ID is read
        with db.begin() as conn:
            new_id = conn.execute(stmt, img=b64str).scalar()
    except Exception as e:
        print(e)
        return make_error(500, "Issue when inserting image")
    return jsonify({'id': new_id})

def init_connection_pool() -> sqlalchemy.engine.base.Engine:
    return connect()

def init_connection_pool_replica() -> sqlalchemy.engine.base.Engine:
    return connect_replica()

def make_error(status_code, message):
    response = jsonify({
        'status': status_code,
        'message': message
    })
    response.status_code = status_code
    return response
