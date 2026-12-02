FROM python:3.12-slim
RUN addgroup --gid 10001 app && adduser --uid 10001 --gid 10001 --disabled-password --gecos '' app
WORKDIR /app
COPY app.py /app/app.py
COPY static /app/static
RUN mkdir -p /data && chown -R 10001:10001 /app /data
USER 10001:10001
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SUPPORTHUB_DB=/data/supporthub.db PORT=8080
EXPOSE 8080
ENTRYPOINT ["python","/app/app.py"]
