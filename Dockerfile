# Imagen de producción: liviana, usuario sin privilegios y sin secretos dentro.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBUG=False

WORKDIR /app
COPY requirements.txt requirements-prod.txt ./
RUN pip install --no-cache-dir -r requirements-prod.txt

COPY . .
RUN SECRET_KEY=solo-para-collectstatic DB_ENGINE=sqlite \
    python manage.py collectstatic --noinput \
 && useradd --create-home --uid 10001 app && mkdir -p logs && chown -R app:app /app
USER app

EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn sistemaPrecios.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 3 --timeout 60"]
