.PHONY: run build test stop

IMAGE := voiceguard-yubi:submission

run:
	docker build -t $(IMAGE) .
	docker run --rm --name voiceguard-yubi -p 8000:8000 $(IMAGE)

build:
	docker build -t $(IMAGE) .

test:
	cd src/backend && .venv/Scripts/python.exe -m pytest -c ../../pytest.ini -v ../../tests

stop:
	-docker rm -f voiceguard-yubi
