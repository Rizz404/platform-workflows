FROM docker.io/library/golang:1.27-alpine@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build
WORKDIR /src
COPY go.mod main.go ./
RUN CGO_ENABLED=0 GOOS=linux go build -trimpath -o /out/server .

FROM scratch AS binaries
COPY --from=build /out/server /

FROM docker.io/library/alpine:3.24@sha256:0f49f331d9212aff11b932863be4eb01cdf962969aa86dab7d1ee21ac6f5f52b
RUN apk add --no-cache \
    'libcrypto3>=3.5.10-r0' \
    'libssl3>=3.5.10-r0' \
    'busybox>=1.37.0-r35' \
    'busybox-binsh>=1.37.0-r35' \
    'ssl_client>=1.37.0-r35'
RUN addgroup -S app && adduser -S -G app app
COPY --from=binaries /server /usr/local/bin/server
USER app
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s CMD wget -qO- http://127.0.0.1:8080/api/health || exit 1
ENTRYPOINT ["/usr/local/bin/server"]
