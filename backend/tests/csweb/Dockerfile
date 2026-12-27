# CSWeb de test : version officielle figée, jamais utilisé en production.
FROM docker.io/library/php:8.1-apache
RUN apt-get update \
    && apt-get install -y --no-install-recommends git unzip libzip-dev \
    && docker-php-ext-install pdo_mysql zip \
    && a2enmod rewrite
# CSWeb 8.1.6, avec ses dépendances (le dossier vendor est dans le dépôt).
RUN git clone --depth 1 --branch v8.1.6-2026-11-09 https://github.com/csprousers/csweb /tmp/csweb \
    && test "$(git -C /tmp/csweb rev-parse HEAD)" = 2dcdd0768459beb2216e23f71d87ea24c1446f06 \
    && cp -a /tmp/csweb/. /var/www/html/ \
    && rm -rf /tmp/csweb /var/www/html/.git \
    && chown -R www-data:www-data /var/www/html
COPY preparer.php /preparer.php
