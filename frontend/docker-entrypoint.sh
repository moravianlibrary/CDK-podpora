#!/bin/sh
set -e

cat > /usr/share/nginx/html/config.js << CONFIG
window.ENV = {
  VITE_GA_MEASUREMENT_ID: '${VITE_GA_MEASUREMENT_ID:-}',
  VITE_CDK_API_URL: '${VITE_CDK_API_URL:-}',
  VITE_CDK_CLIENT_URL: '${VITE_CDK_CLIENT_URL:-}',
  VITE_SUPPORT_EMAIL: '${VITE_SUPPORT_EMAIL:-}',
  VITE_ADMIN_ROLES: '${VITE_ADMIN_ROLES:-}'
};
CONFIG

exec /docker-entrypoint.sh "$@"
