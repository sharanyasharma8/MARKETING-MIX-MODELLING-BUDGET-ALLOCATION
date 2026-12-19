FROM astrocrpublic.azurecr.io/runtime:3.2-1-python-3.12

COPY packages.txt .
RUN /usr/local/airflow/bin/install-os-packages

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
