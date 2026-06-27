# Airflow image for the Compose deployment: official Airflow + the Docker
# provider so dags/evaluate_agent_docker.py can launch DockerOperator tasks.
FROM apache/airflow:2.10.4-python3.12

# Installed as the default "airflow" user, so it lands on the user's import path.
RUN pip install --no-cache-dir "apache-airflow-providers-docker>=3.14.0"
