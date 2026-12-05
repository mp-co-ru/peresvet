from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker/compose/docker-compose.rabbitmq.yml"
DOCKERFILE = ROOT / "docker/docker-files/rabbitmq/Dockerfile"


def test_rabbitmq_config_is_baked_into_the_image():
    compose = COMPOSE.read_text(encoding="utf-8")
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")

    assert "image: prs-rabbitmq:4.1.1" in compose
    assert "context: ../docker-files/rabbitmq" in compose
    assert "/etc/rabbitmq/definitions.json" not in compose
    assert "/etc/rabbitmq/enabled_plugins" not in compose
    assert "/etc/rabbitmq/rabbitmq.conf" not in compose
    assert "COPY rabbitmq.conf /etc/rabbitmq/rabbitmq.conf" in dockerfile
    assert "COPY enabled_plugins /etc/rabbitmq/enabled_plugins" in dockerfile
    assert "COPY definitions.json /etc/rabbitmq/definitions.json" in dockerfile

    for packaging in (
        ROOT / "packaging/build_product_distribution.sh",
        ROOT / "packaging/build_dev_distribution.sh",
    ):
        text = packaging.read_text(encoding="utf-8")
        assert "docker/docker-files/rabbitmq/Dockerfile" in text
