# Cloud-Final

Trabajo final de Cloud Computing (ITBA, primer cuatrimestre de 2022): llevar a Google Cloud la aplicación web que genera
caras con StyleGAN2 (mi proyecto final de la carrera).

El código de este repositorio es de Agustín Roca ([@AgustinRoca](https://github.com/AgustinRoca)). La infraestructura en
Terraform, hecha en grupo con Lucía Torrusio ([@luciatorrusio](https://github.com/luciatorrusio)), Luciana Diaz Kralj
([@lulydk](https://github.com/lulydk)) y Nicolás Britos ([@nicobritos](https://github.com/nicobritos)), está en
[Cloud-Terraform](https://github.com/AgustinRoca/Cloud-Terraform).

**Estado:** trabajo práctico terminado, sin mantenimiento. Estaba desplegado en el proyecto de GCP
`innocenceprojectcloud`, cuyos nombres siguen fijos en el código.

## Arquitectura

1. La webapp (Vue) llama al API Gateway (`cloud_runs/api.yaml`), que redirige a dos servicios en Cloud Run.
2. `image_service` lee y guarda imágenes en Cloud SQL (PostgreSQL, primaria más réplica de lectura).
3. `gpu_service` publica cada pedido en el tópico Pub/Sub `task` y espera la respuesta en la suscripción
   `task_response-sub`.
4. Las instancias del grupo con GPU consumen `task-sub`, generan las imágenes y publican el resultado en
   `task_response`.

## Estructura

| Carpeta | Contenido |
| --- | --- |
| `webapp/` | Aplicación web en Vue 3 + Vuetify 3 (beta) |
| `cloud_runs/api.yaml` | Definición OpenAPI 2.0 del API Gateway |
| `cloud_runs/image_service/` | Servicio Flask de imágenes sobre Cloud SQL |
| `cloud_runs/gpu_service/` | Servicio Flask que encola pedidos en Pub/Sub |
| `gpu_mig/original_code/` | API original con StyleGAN2 (TensorFlow 1.14, CUDA 10.0) que corre en las instancias con GPU |
| `gpu_mig/cpu_mock/` | Versión de prueba sin GPU: responde con las imágenes de `input_images/` |

## Requisitos

- Python 3 (los Dockerfile usan `python:3.6` para `gpu_service` y `python:3` para el resto)
- Node.js 16 (las dependencias de Vue CLI 4 no aceptan versiones más nuevas) y Yarn 1 para la webapp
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
gcloud run deploy imageservice --source . --region us-central1 --set-env-vars DB_PASS=<contraseña>
gcloud run deploy gpuservice --source . --region us-central1
```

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

## Licencia

El código propio está bajo la [licencia MIT](LICENSE). El código de StyleGAN2 en `gpu_mig/original_code/api/dnnlib` y
`gpu_mig/original_code/api/src/stylegan2` es de NVIDIA, bajo la Nvidia Source Code License-NC (uso no comercial).
