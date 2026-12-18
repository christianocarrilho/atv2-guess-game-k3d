variable "VERSION" {
  default = "1.0.0"
}

variable "BUILD_REVISION" {
  default = ""

  validation {
    condition     = can(regex("^[0-9a-f]{40}$", BUILD_REVISION))
    error_message = "BUILD_REVISION must be a full git SHA."
  }
}

group "default" {
  targets = ["backend", "frontend"]
}

target "common" {
  context = "."

  contexts = {
    game = "https://github.com/fams/guess_game.git#2c159435e19104f7453e2e6001373ba891487de1"
  }

  platforms = [
    "linux/amd64",
    "linux/arm64",
  ]

  labels = {
    "org.opencontainers.image.revision" = BUILD_REVISION
    "org.opencontainers.image.version"  = VERSION
  }
}

target "backend" {
  inherits   = ["common"]
  dockerfile = "docker/Dockerfile.backend"
  tags       = ["docker.io/christianocarrilho/guess-game-backend:${VERSION}"]
}

target "frontend" {
  inherits   = ["common"]
  dockerfile = "docker/Dockerfile.frontend"
  tags       = ["docker.io/christianocarrilho/guess-game-frontend:${VERSION}"]
}
