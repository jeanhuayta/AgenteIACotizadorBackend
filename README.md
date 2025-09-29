**🤖 Proyecto IA – Agente IA Cotizador**

Un asistente conversacional inteligente para automatizar consultas de productos, precios, stock y cotizaciones, diseñado con arquitectura moderna y escalable.

**🚀 Tecnologías principales**

LangChain → Orquestación de la lógica de IA.

RAG (Retrieve-Augment-Generate) → Búsquedas semánticas y respuestas enriquecidas con Elasticsearch 8.x.

Memoria de corto plazo → Persistencia de contexto en Cloud SQL (PostgreSQL) con sistema de checkpoints.

**Despliegue en la nube →**

Backend en Docker → Cloud Run (Google Cloud).

Frontend en React / Next.js desplegado en Vercel.

**🎯 Características**

Chatbot especializado en cotizaciones con respuestas contextuales.

Gestión de memoria conversacional para mayor coherencia.

Integración con RAG para enriquecer las respuestas con datos empresariales.

Infraestructura escalable y lista para producción.

**🛠️ Instalación y ejecución local**
1. Clonar repositorio
git clone https://github.com/jeanhuayta/AgenteIACotizador.git
cd backend_agenteia

2. Construir contenedor
docker build -t agente-ia-cotizador .

3. Ejecutar contenedor
docker run -p 8080:8080 agente-ia-cotizador

**☁️ Despliegue en producción**

Backend: subir la imagen Docker a Google Cloud Run.

Base de datos: configurar Cloud SQL (PostgreSQL) con conexión segura.

Frontend: desplegar la UI en Vercel.

**⬇️ Contenido del repositorio**
**Ruta : Descripción**

**PROYECTO5_BACKEND_GCP_CLOUD_RUN.ipynb:**	Notebook Colab con todo el paso a paso para construir el agente.

**PROYECTO5_INGESTA_DATOS_RAG.ipynb:**	Notebook Colab opcional: Carga datos de prueba en base de datos vectorial Elasticsearch.

**productos_Chatbot_RAG.csv:**	Notebook Colab opcional: Datos de prueba para la base de datos vectorial. Se usa en PROYECTO5_INGESTA_DATOS_RAG.ipynb

**productos_Data_Prueba.csv:** Datos de prueba para la base de datos postgres. Datos que contienen codigo de producto, stock y precio.

**backend_agenteia/:**	Carpeta con el microservicio listo para Docker ➜ Cloud Run
  └ app.py	Código Python del agente (API /agent).
  └ Dockerfile	Imagen multistage ligera.
  └ requirements.txt	Dependencias congeladas.

Plantillas FrontEnd (repos externos):

Login con Google → https://github.com/jeanhuayta/AgenteIACotizadorFrontEndVercel

**🗺️ Arquitectura**
<img width="1291" height="420" alt="image" src="https://github.com/user-attachments/assets/f4785891-a57c-4b85-9990-26fb603bdfda" />

1. Usuario interactúa desde el navegador (Vercel).
2. Cloud Run recibe /agent?msg=...&idagente=... y activa LangChain.
3. El agente consulta → Elasticsearch (conocimiento) + PostgreSQL (memoria).
4. GPT‑4.1 genera la respuesta
5. La respuesta JSON vuelve a la UI en tiempo real.
