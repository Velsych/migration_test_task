install:
	uv sync

docker-start:
	docker compose up -d

migration_start:
	uv run python main.py 

migration_docker_run:
	uv run python main.py --source-url postgresql+psycopg2://Alsy:1337@localhost:5432/VMS --target-url postgresql+psycopg2://Alsy:1337@localhost:2345/VMS2
   

