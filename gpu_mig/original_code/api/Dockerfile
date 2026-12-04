FROM tensorflow/tensorflow:1.14.0-gpu-py3
WORKDIR /import_data/api
COPY . /import_data/api
RUN pip install -r requirements.txt
# dlib's face landmark model is not in the repo (100 MB); download it when it's missing
RUN test -f shape_predictor_68_face_landmarks.dat || python -c "import bz2, urllib.request; open('shape_predictor_68_face_landmarks.dat', 'wb').write(bz2.decompress(urllib.request.urlopen('http://dlib.net/files/shape_predictor_68_face_landmarks.dat.bz2').read()))"
