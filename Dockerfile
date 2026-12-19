FROM astrocrpublic.azurecr.io/runtime:3.2-1-python-3.12

COPY src/mmm_decision_lab /usr/local/airflow/dags/mmm_decision_lab
ENV PYTHONPATH="/usr/local/airflow/dags:/usr/local/airflow"
