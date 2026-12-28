FROM node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400
ENV CI=true FIREBASE_CLI_DISABLE_UPDATE_CHECK=true FIREBASE_EMULATORS_PATH=/opt/emulators JAVA_TOOL_OPTIONS="-Xms32m -Xmx220m"
RUN apk add --no-cache openjdk25-jre-headless && npm install -g firebase-tools@16.0.1 --ignore-scripts --no-audit --no-fund
RUN mkdir -p /opt/emulators /state /srv && chown node:node /opt/emulators /state /srv
USER node
WORKDIR /srv
COPY firebase.json database.rules.json ./
RUN firebase setup:emulators:database
ENTRYPOINT ["firebase","emulators:start","--only","auth,database","--project","demo-foodapp36","--import=/state/current","--export-on-exit=/state/current"]
