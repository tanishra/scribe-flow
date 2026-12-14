variable "project" {
  type    = string
  default = "authograph"
}

variable "environment" {
  type    = string
  default = "staging"
  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "environment must be staging or production."
  }
}

variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "vpc_cidr" {
  type    = string
  default = "10.42.0.0/16"
}

variable "az_count" {
  type    = number
  default = 2
}

variable "container_image" {
  type        = string
  description = "Immutable image tag, for example ghcr.io/org/authograph:sha."
}

variable "api_desired_count" {
  type    = number
  default = 2
}

variable "worker_desired_count" {
  type    = number
  default = 2
}

variable "api_cpu" {
  type    = number
  default = 1024
}

variable "api_memory" {
  type    = number
  default = 2048
}

variable "worker_cpu" {
  type    = number
  default = 1024
}

variable "worker_memory" {
  type    = number
  default = 2048
}

variable "db_instance_class" {
  type    = string
  default = "db.r6g.large"
}

variable "db_name" {
  type    = string
  default = "authograph"
}

variable "db_username" {
  type    = string
  default = "authograph"
}

variable "redis_node_type" {
  type    = string
  default = "cache.r6g.large"
}

variable "certificate_arn" {
  type        = string
  default     = ""
  description = "Optional ACM certificate for HTTPS. Leave empty for HTTP-only staging experiments."
}

variable "public_app_url" {
  type = string
}

variable "public_api_url" {
  type = string
}

variable "cdn_base_url" {
  type    = string
  default = ""
}

variable "openai_api_key" {
  type      = string
  sensitive = true
  default   = ""
}

variable "google_api_key" {
  type      = string
  sensitive = true
  default   = ""
}

variable "tavily_api_key" {
  type      = string
  sensitive = true
  default   = ""
}

variable "razorpay_key_id" {
  type      = string
  sensitive = true
  default   = ""
}

variable "razorpay_key_secret" {
  type      = string
  sensitive = true
  default   = ""
}

variable "razorpay_webhook_secret" {
  type      = string
  sensitive = true
  default   = ""
}

variable "linkedin_client_id" {
  type      = string
  sensitive = true
  default   = ""
}

variable "linkedin_client_secret" {
  type      = string
  sensitive = true
  default   = ""
}

variable "linkedin_redirect_uri" {
  type    = string
  default = ""
}

variable "metrics_token" {
  type      = string
  sensitive = true
  default   = ""
}

variable "sentry_dsn" {
  type      = string
  sensitive = true
  default   = ""
}

variable "otel_exporter_otlp_endpoint" {
  type    = string
  default = ""
}
