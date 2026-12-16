.PHONY: build up down

# Three commands, all through `docker compose` (the names are in compose.yaml):
#
#   make build   build every image; the tests run inside the build
#   make up      the calibration bench (3001) and the notebooks (8881)
#   make down    stop and remove the containers
#
# Every container name starts with NAME, and the ports clash with no sister
# library. A second copy:
#   make up NAME=rt-dev TARATURA_PORT=3101 RAINFALL_THRESHOLDS_PORT=8891
NAME ?= $(or $(RAINFALL_THRESHOLDS_NAME),rainfall-thresholds)
TARATURA_PORT ?= 3001
RAINFALL_THRESHOLDS_PORT ?= 8881
export RAINFALL_THRESHOLDS_NAME := $(NAME)
export TARATURA_PORT RAINFALL_THRESHOLDS_PORT

build:
	docker compose --profile checks build

up:
	docker compose up --detach
	@echo "Calibration bench: http://localhost:$(TARATURA_PORT)"
	@echo "Notebooks:         http://localhost:$(RAINFALL_THRESHOLDS_PORT)"

down:
	docker compose --profile checks down --remove-orphans
