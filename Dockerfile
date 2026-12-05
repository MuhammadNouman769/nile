FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN SECRET_KEY=build-only DATA_DIR=/tmp/build python manage.py collectstatic --noinput
VOLUME /data
EXPOSE 8000
CMD ["sh", "start.sh"]
