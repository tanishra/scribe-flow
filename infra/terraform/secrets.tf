resource "aws_secretsmanager_secret" "app" {
  name                    = "${local.name}/app"
  recovery_window_in_days = 7
}

locals {
  database_url = format(
    "postgresql://%s:%s@%s:5432/%s",
    var.db_username,
    random_password.db.result,
    aws_db_instance.main.address,
    var.db_name,
  )
  redis_url = "redis://${aws_elasticache_cluster.main.cache_nodes[0].address}:6379/0"

  app_secrets = {
    SECRET_KEY                  = random_password.secret.result
    ENCRYPTION_KEY              = base64encode(random_password.fernet.result)
    DATABASE_URL                = local.database_url
    OPENAI_API_KEY              = var.openai_api_key
    GOOGLE_API_KEY              = var.google_api_key
    TAVILY_API_KEY              = var.tavily_api_key
    RAZORPAY_KEY_ID             = var.razorpay_key_id
    RAZORPAY_KEY_SECRET         = var.razorpay_key_secret
    RAZORPAY_WEBHOOK_SECRET     = var.razorpay_webhook_secret
    LINKEDIN_CLIENT_ID          = var.linkedin_client_id
    LINKEDIN_CLIENT_SECRET      = var.linkedin_client_secret
    LINKEDIN_REDIRECT_URI       = var.linkedin_redirect_uri
    METRICS_TOKEN               = var.metrics_token
    SENTRY_DSN                  = var.sentry_dsn
    OTEL_EXPORTER_OTLP_ENDPOINT = var.otel_exporter_otlp_endpoint
  }
}

resource "aws_secretsmanager_secret_version" "app" {
  secret_id     = aws_secretsmanager_secret.app.id
  secret_string = jsonencode(local.app_secrets)
}
