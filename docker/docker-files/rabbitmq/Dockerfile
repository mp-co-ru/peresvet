FROM rabbitmq:4.1.1-management

# Файлы лежат в образе, а не в bind-mount.
# Если хостового файла нет, Docker создаёт на его месте каталог и не может
# смонтировать его на файл внутри контейнера. Брокер тогда не стартует.
COPY rabbitmq.conf /etc/rabbitmq/rabbitmq.conf
COPY enabled_plugins /etc/rabbitmq/enabled_plugins
COPY definitions.json /etc/rabbitmq/definitions.json
