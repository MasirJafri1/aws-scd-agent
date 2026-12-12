resource "aws_security_group" "app" {
  count       = var.enable_ec2 ? 1 : 0
  name        = "${var.project_name}-ec2-sg"
  description = "No public inbound ports; access via AWS SSM Session Manager only."
  vpc_id      = var.vpc_id
  tags        = local.common_tags

  dynamic "ingress" {
    for_each = var.allow_public_app_port ? [1] : []
    content {
      description = "Temporary Streamlit demo access on port 8501"
      from_port   = 8501
      to_port     = 8501
      protocol    = "tcp"
      cidr_blocks = ["0.0.0.0/0"]
    }
  }

  egress {
    description = "Outbound HTTPS for Bedrock, S3, and SSM"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "app" {
  count                       = var.enable_ec2 ? 1 : 0
  ami                         = var.ami_id
  instance_type               = var.instance_type
  subnet_id                   = var.subnet_id
  vpc_security_group_ids      = [aws_security_group.app[0].id]
  associate_public_ip_address = var.associate_public_ip
  iam_instance_profile = (
    length(trimspace(var.existing_instance_profile_name)) > 0
    ? var.existing_instance_profile_name
    : aws_iam_instance_profile.app[0].name
  )

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required" # IMDSv2 required
    http_put_response_hop_limit = 2          # Required for Docker containers to reach IMDSv2
  }

  root_block_device {
    encrypted   = true
    volume_size = 20
    volume_type = "gp3"
  }

  user_data = <<-EOF
    #!/bin/bash
    set -euo pipefail
    dnf install -y docker aws-cli tar gzip
    systemctl enable --now docker
    mkdir -p /opt/universal-agent/data
  EOF

  tags = merge(local.common_tags, { Name = "${var.project_name}-app" })
}
