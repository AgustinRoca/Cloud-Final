# Cloud-Final

Trabajo final de Cloud Computing (ITBA, primer cuatrimestre de 2022): llevar a Google Cloud la aplicación web que genera
caras con StyleGAN2 (mi proyecto final de la carrera).

El código de este repositorio es de Agustín Roca ([@AgustinRoca](https://github.com/AgustinRoca)), salvo el de terceros
que se indica en [Licencia](#licencia). La infraestructura en Terraform del TP2, hecha en grupo con Lucía Torrusio
([@luciatorrusio](https://github.com/luciatorrusio)), Luciana Diaz Kralj ([@lulydk](https://github.com/lulydk)) y
Nicolás Britos ([@nicobritos](https://github.com/nicobritos)), está en
[Cloud-Terraform](https://github.com/AgustinRoca/Cloud-Terraform). No despliega esta versión: los nombres de los
tópicos, de los servicios y del proyecto no coinciden.

**Estado:** trabajo práctico terminado, sin mantenimiento. Estaba desplegado en el proyecto de GCP
`innocenceprojectcloud`, cuyos nombres siguen fijos en el código. En 2026 se corrigieron varios errores: un pedido a
`gpu_service` podía quedar esperando para siempre, el formulario de rasgos mandaba `noseTip` dos veces y corría los
siguientes, `image_service` no arrancaba si se construía de nuevo (Werkzeug 3) y los diálogos de resultados no volvían
a abrirse después de cerrarlos con Esc.

## Arquitectura

1. La webapp (Vue) llama al API Gateway (`cloud_runs/api.yaml`), que redirige a dos servicios en Cloud Run.
2. `image_service` lee y guarda imágenes en Cloud SQL (PostgreSQL, primaria más réplica de lectura).
3. `gpu_service` publica cada pedido en el tópico Pub/Sub `task` y espera la respuesta en la suscripción
   `task_response-sub`.
4. Un consumidor de `task-sub` genera las imágenes y publica el resultado en `task_response`, con el ID del pedido en
   el atributo `id`. Si no llega una respuesta en `RESPONSE_TIMEOUT` segundos, `gpu_service` contesta 504.

El único consumidor que existe es el mock sin GPU (`gpu_mig/cpu_mock`), que responde con imágenes de ejemplo.
`original_code` es la API HTTP original con StyleGAN2 y nunca se conectó a Pub/Sub, así que el camino con GPU no
quedó armado.

## Estructura

| Carpeta | Contenido |
| --- | --- |
| `webapp/` | Aplicación web en Vue 3 + Vuetify 3 (beta) |
| `cloud_runs/api.yaml` | Definición OpenAPI 2.0 del API Gateway |
| `cloud_runs/image_service/` | Servicio Flask de imágenes sobre Cloud SQL |
| `cloud_runs/gpu_service/` | Servicio Flask que encola pedidos en Pub/Sub |
| `gpu_mig/original_code/` | API HTTP original con StyleGAN2 (TensorFlow 1.14, CUDA 10.0), sin conexión a Pub/Sub |
| `gpu_mig/cpu_mock/` | Consumidor de prueba sin GPU: responde con las imágenes de `input_images/` |
| `tests/` | Pruebas de los servicios con un Pub/Sub falso y SQLite |

## Requisitos

- Python 3 (los Dockerfile usan `python:3.6` para `gpu_service` y `python:3.10` para el resto)
- Node.js 16 (las dependencias de Vue CLI 5 no aceptan versiones más nuevas) y Yarn 1 para la webapp
- Docker y la CLI `gcloud` para desplegar
- Para `original_code`: GPU NVIDIA con CUDA 10.0 y cuDNN 7.4 (ver
  [su README](gpu_mig/original_code/api/README.md))
- El modelo de landmarks de dlib (`shape_predictor_68_face_landmarks.dat`, 100 MB) no está en el repo: el Dockerfile de
  `original_code` lo descarga de [dlib.net](http://dlib.net/files/shape_predictor_68_face_landmarks.dat.bz2)

## Configuración

`image_service` y `cpu_mock` leen la base de datos de variables de entorno:

| Variable | Valor por defecto |
| --- | --- |
| `DB_PASS` | (obligatoria) |
| `DB_USER` | `postgres` |
| `DB_NAME` | `images` |
| `INSTANCE_HOST` | `10.0.2.4` (primaria) |
| `REPLICA_HOST` | `10.0.2.6` (réplica de lectura) |

`gpu_service` espera cada respuesta hasta `RESPONSE_TIMEOUT` segundos (290 por defecto). Tiene que ser menor que el
timeout de Cloud Run del servicio (300 s si no se despliega con `--timeout`); API Gateway corta a los 600 s (`deadline`
en `api.yaml`).

Los nombres del proyecto de GCP y de los tópicos de Pub/Sub están fijos en `cloud_runs/gpu_service/main.py` y
`gpu_mig/cpu_mock/compute_engine_poll.py`. La URL del API que usa la webapp está en `webapp/.env`
(`VUE_APP_API_URL`).

## Uso

Webapp:

```bash
cd webapp
yarn install --frozen-lockfile
yarn serve    # desarrollo
yarn build    # genera dist/
```

Servicios de Cloud Run (desde la carpeta de cada servicio):

```bash
gcloud run deploy imageservice --source . --region us-central1 --vpc-connector <conector> --set-env-vars DB_PASS=<contraseña>
gcloud run deploy gpuservice --source . --region us-central1
```

`imageservice` llega a Cloud SQL por IP privada, así que necesita un conector de Acceso a VPC sin servidores en la red
de la base. Para generaciones de más de 290 s, desplegar `gpuservice` con
`--timeout 600 --set-env-vars RESPONSE_TIMEOUT=590`.

API Gateway:

```bash
gcloud api-gateway api-configs create <config> --api=<api> --openapi-spec=cloud_runs/api.yaml
```

Mock sin GPU (en una instancia con acceso a Pub/Sub y a la réplica):

```bash
cd gpu_mig/cpu_mock
docker build -t cpu-mock .
docker run -e DB_PASS=<contraseña> cpu-mock
```

## Pruebas

`tests/` prueba `gpu_service` contra el mock a través de un Pub/Sub falso en memoria (pedidos, validación, errores,
respuestas de otros pedidos y el tiempo de espera) e `image_service` sobre SQLite:

```bash
pip install pytest -r cloud_runs/gpu_service/requirements.txt -r cloud_runs/image_service/requirements.txt -r gpu_mig/cpu_mock/requirements.txt
pytest tests
```

CI corre estas pruebas con Python 3.10, construye la imagen Docker de cada servicio e importa el servicio adentro, y
compila la webapp.

## Licencia

El código propio está bajo la [licencia MIT](LICENSE). El código de StyleGAN2 en `gpu_mig/original_code/api/dnnlib` y
`gpu_mig/original_code/api/src/stylegan2` es de NVIDIA, bajo la Nvidia Source Code License-NC (uso no comercial).
`gpu_mig/original_code/api/src/generator/align_face.py` es de [lzhbrian](https://lzhbrian.me), adaptado
del script de alineación de [ffhq-dataset](https://github.com/NVlabs/ffhq-dataset) de NVIDIA, que está bajo
CC BY-NC-SA 4.0.
