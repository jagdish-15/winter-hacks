.PHONY: build deploy test local tables

build:
	sam build

deploy:
	sam build
	sam deploy

test:
	pytest engine backend

local:
	sam local start-api

tables:
	python pipeline/build_tables/build.py
	python pipeline/build_tables/load.py
