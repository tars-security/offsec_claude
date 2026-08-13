FROM node:22-alpine

RUN apk add --no-cache \
    curl \
    python3 \
    py3-pip \
    git \
    jq \
    bash \
    unzip \
    ca-certificates

# ffuf
ARG FFUF_VERSION=2.1.0
RUN curl -fsSL "https://github.com/ffuf/ffuf/releases/download/v${FFUF_VERSION}/ffuf_${FFUF_VERSION}_linux_amd64.tar.gz" \
    | tar -xz -C /usr/local/bin ffuf \
    && chmod +x /usr/local/bin/ffuf

RUN npm install -g tsx @anthropic-ai/claude-code

WORKDIR /workspace

CMD ["/bin/bash"]
