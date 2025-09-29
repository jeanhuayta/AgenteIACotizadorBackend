# 1. Imagen base: Usa una versión específica y ligera de Python.
# Cambia "3.11" por la versión que usas en tu entorno virtual (ej: 3.10, 3.9).
# La etiqueta "-slim" asegura una imagen mucho más pequeña.
FROM python:3.11.4-slim

# 2. Configura variables de entorno para Python.
# PYTHONUNBUFFERED: Asegura que los 'print()' se muestren en los logs de Docker al instante.
# PYTHONDONTWRITEBYTECODE: Evita que Python cree archivos .pyc, innecesarios en un contenedor.
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# 3. Establece el directorio de trabajo.
WORKDIR /app

# 4. Copia e instala las dependencias.
# Copiar 'requirements.txt' primero aprovecha el caché de Docker.
# Si no cambias las dependencias, Docker no las reinstalará cada vez.
COPY requirements.txt requirements.txt
RUN pip install --no-cache-dir --upgrade pip -r requirements.txt

# 5. Copia el resto del código de tu aplicación al contenedor.
COPY . .

# 6. Expone el puerto en el que correrá la aplicación.
EXPOSE 8080

# 7. Comando para ejecutar la aplicación.
# Usa Gunicorn, un servidor de producción robusto.
# "main:app" significa: busca en el archivo 'main.py' la instancia de Flask llamada 'app'.
# Si tu archivo se llama 'app.py', cámbialo a "app:app".
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--timeout", "120", "app:app"]
