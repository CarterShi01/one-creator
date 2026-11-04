packer {
  required_version = "= 1.16.2"

  required_plugins {
    digitalocean = {
      source  = "github.com/digitalocean/digitalocean"
      version = "= 1.4.2"
    }
  }
}

variable "digitalocean_api_token" {
  type      = string
  sensitive = true
  default   = env("DIGITALOCEAN_API_TOKEN")

  validation {
    condition     = length(var.digitalocean_api_token) > 0
    error_message = "DIGITALOCEAN_API_TOKEN is required only by the Packer build process."
  }
}

variable "source_revision" {
  type = string

  validation {
    condition     = can(regex("^[0-9a-f]{40}$", var.source_revision))
    error_message = "Source revision must be one lowercase 40-character Git commit."
  }
}

variable "image_version" {
  type = string

  validation {
    condition     = length(var.image_version) <= 32 && can(regex("^[0-9]+\\.[0-9]+\\.[0-9]+(-[0-9A-Za-z.-]+)?$", var.image_version))
    error_message = "Image version must be a release-like version."
  }
}

variable "official_home" {
  type = string

  validation {
    condition     = can(regex("^https://[A-Za-z0-9.-]+(:[0-9]+)?/?$", var.official_home))
    error_message = "Official Home must be one credential-free HTTPS origin."
  }
}

variable "host_bundle_path" {
  type = string

  validation {
    condition     = fileexists(var.host_bundle_path)
    error_message = "Host bundle path must identify the reviewed host source bundle."
  }
}

variable "host_bundle_sha256" {
  type = string

  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.host_bundle_sha256))
    error_message = "Host bundle SHA-256 must be lowercase SHA-256."
  }
}

variable "installer_path" {
  type = string

  validation {
    condition     = fileexists(var.installer_path)
    error_message = "Installer path must identify a published checksum-bound launcher."
  }
}

variable "installer_sha256" {
  type = string

  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.installer_sha256))
    error_message = "Installer SHA-256 must be lowercase SHA-256."
  }
}

variable "release_archive_path" {
  type = string

  validation {
    condition     = fileexists(var.release_archive_path)
    error_message = "Release archive path must identify the signed Personal release."
  }
}

variable "release_sha256" {
  type = string

  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.release_sha256))
    error_message = "Release SHA-256 must be lowercase SHA-256."
  }
}

variable "region" {
  type    = string
  default = "nyc3"
}

variable "build_size" {
  type    = string
  default = "s-2vcpu-4gb"
}

source "digitalocean" "contextoctopus" {
  api_token        = var.digitalocean_api_token
  image            = "ubuntu-24-04-x64"
  region           = var.region
  size             = var.build_size
  ssh_username     = "root"
  ssh_timeout      = "20m"
  monitoring       = false
  ipv6             = false
  droplet_name     = "contextoctopus-marketplace-${var.image_version}"
  snapshot_name    = "contextoctopus-${var.image_version}-${formatdate("YYYYMMDD-hhmmss", timestamp())}"
  snapshot_regions = [var.region]
  tags = [
    "contextoctopus-marketplace-build",
    "source-${substr(var.source_revision, 0, 12)}",
  ]
  user_data = <<-CLOUDINIT
    #cloud-config
    package_update: false
    package_upgrade: false
  CLOUDINIT
}

build {
  name    = "contextoctopus-digitalocean-marketplace"
  sources = ["source.digitalocean.contextoctopus"]

  provisioner "shell" {
    inline = [
      "cloud-init status --wait",
      "install -d -o root -g root -m 0700 /tmp/contextoctopus-image-inputs",
      "install -d -o root -g root -m 0700 /tmp/contextoctopus-image-inputs/files",
    ]
  }

  provisioner "file" {
    source      = var.host_bundle_path
    destination = "/tmp/contextoctopus-image-inputs/contextoctopus-host.tar.gz"
  }

  provisioner "file" {
    source      = var.installer_path
    destination = "/tmp/contextoctopus-image-inputs/contextoctopus-installer"
  }

  provisioner "file" {
    source      = var.release_archive_path
    destination = "/tmp/contextoctopus-image-inputs/contextoctopus-personal.tar.gz"
  }

  provisioner "file" {
    source      = "${path.root}/host-requirements.lock"
    destination = "/tmp/contextoctopus-image-inputs/host-requirements.lock"
  }

  provisioner "file" {
    source      = "${path.root}/image-contract.json"
    destination = "/tmp/contextoctopus-image-inputs/image-contract.json"
  }

  provisioner "file" {
    source      = "${path.root}/host_bundle.py"
    destination = "/tmp/contextoctopus-image-inputs/host_bundle.py"
  }

  provisioner "file" {
    source      = "${path.root}/files/"
    destination = "/tmp/contextoctopus-image-inputs/files"
  }

  provisioner "shell" {
    script = "${path.root}/scripts/010-install-image.sh"
    environment_vars = [
      "SOURCE_REVISION=${var.source_revision}",
      "IMAGE_VERSION=${var.image_version}",
      "OFFICIAL_HOME=${var.official_home}",
      "HOST_BUNDLE_SHA256=${var.host_bundle_sha256}",
      "INSTALLER_SHA256=${var.installer_sha256}",
      "RELEASE_SHA256=${var.release_sha256}",
    ]
  }

  provisioner "file" {
    source      = "${path.root}/scripts/900-clean-image.sh"
    destination = "/run/contextoctopus-clean-image.sh"
  }

  provisioner "file" {
    source      = "${path.root}/scripts/990-validate-image.sh"
    destination = "/run/contextoctopus-validate-image.sh"
  }

  # Upload both finalizers before deleting Packer's SSH key, then execute them
  # in one authenticated communicator session. A reconnect cannot accidentally
  # become a hidden requirement after image cleanup.
  provisioner "shell" {
    inline = [
      "chmod 0700 /run/contextoctopus-clean-image.sh /run/contextoctopus-validate-image.sh",
      "CONTEXTOCTOPUS_PACKER_BUILD=1 /run/contextoctopus-clean-image.sh",
      "/run/contextoctopus-validate-image.sh",
    ]
  }

  post-processor "manifest" {
    output     = "${path.root}/manifest.json"
    strip_path = true
  }
}
