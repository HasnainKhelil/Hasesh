FROM python:3.12-slim AS build
WORKDIR /code
COPY pyproject.toml .
COPY src src
RUN pip wheel --wheel-dir=/wheels ".[api,pdf,xbrl,data,postgres]"
FROM python:3.12-slim
COPY --from=build /wheels /wheels
RUN pip install --no-index --find-links=/wheels "hasesh[api,pdf,xbrl,data,postgres]" && useradd -m analyst
WORKDIR /home/analyst
USER analyst
CMD ["uvicorn","fin_statement_parser.api:app","--host","0.0.0.0","--port","8000"]
