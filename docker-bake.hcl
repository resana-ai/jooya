# Native jobs export each web image by digest before joining the versioned index.
variable "NATIVE_BY_DIGEST" { default = "false" }

variable "TAG" { default = "dev" }
variable "REGISTRY" { default = "ghcr.io/resana-ai/jooya" }

group "default" { targets = ["api", "chat", "agent", "apply", "browser", "web"] }

target "_python" {
  dockerfile = "deploy/docker/python.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
}

target "_next" {
  dockerfile = "deploy/docker/next.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
}

target "api" {
  inherits = ["_python"]
  args     = { APP = "api" }
  tags     = ["${REGISTRY}/api:${TAG}"]
}

target "chat" {
  inherits = ["_python"]
  args     = { APP = "chat" }
  tags     = ["${REGISTRY}/chat:${TAG}"]
}

target "agent" {
  inherits = ["_python"]
  args     = { APP = "agent" }
  tags     = ["${REGISTRY}/agent:${TAG}"]
}

target "apply" {
  inherits = ["_python"]
  args     = { APP = "apply" }
  tags     = ["${REGISTRY}/apply:${TAG}"]
}

target "browser" {
  inherits = ["_python"]
  args     = { APP = "browser" }
  tags     = ["${REGISTRY}/browser:${TAG}"]
}

target "web" {
  inherits = ["_next"]
  args     = { APP = "web" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/web:${TAG}"]
}
