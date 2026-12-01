FROM python:3.11-slim
RUN useradd -m -u 1000 user
WORKDIR /home/user/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=user . .
RUN mkdir -p data && chown user data && chown user .
USER user
ENV PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8
EXPOSE 7860
CMD ["python", "start.py"]
