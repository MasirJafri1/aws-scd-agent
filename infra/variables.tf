variable "aws_region" {
  description = "AWS region for project-owned resources."
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Project prefix for resource naming and tags."
  type        = string
  default     = "universal-agent"
}

variable "enable_s3" {
  description = "Enable private encrypted S3 bucket for document storage."
  type        = bool
  default     = false
}

variable "s3_prefix" {
  description = "Scoped S3 key prefix for uploaded documents."
  type        = string
  default     = "universal-agent/"
}

variable "enable_ec2" {
  description = "Enable SSM-managed EC2 instance for demo hosting."
  type        = bool
  default     = false
}

variable "associate_public_ip" {
  description = "Attach a public IP for outbound HTTPS (SSM/Docker/API) while keeping zero inbound ports."
  type        = bool
  default     = false
}

variable "allow_public_app_port" {
  description = "Temporarily open TCP 8501 for direct browser demo access (default false)."
  type        = bool
  default     = false
}

variable "vpc_id" {
  description = "Existing organizer-approved VPC ID (required when enable_ec2 is true)."
  type        = string
  default     = ""

  validation {
    condition     = !var.enable_ec2 || length(trimspace(var.vpc_id)) > 0
    error_message = "vpc_id must be provided when enable_ec2 is true."
  }
}

variable "subnet_id" {
  description = "Existing organizer-approved private/isolated subnet ID (required when enable_ec2 is true)."
  type        = string
  default     = ""

  validation {
    condition     = !var.enable_ec2 || length(trimspace(var.subnet_id)) > 0
    error_message = "subnet_id must be provided when enable_ec2 is true."
  }
}

variable "ami_id" {
  description = "Approved Amazon Linux 2023 / Ubuntu AMI ID (required when enable_ec2 is true)."
  type        = string
  default     = ""

  validation {
    condition     = !var.enable_ec2 || length(trimspace(var.ami_id)) > 0
    error_message = "ami_id must be provided when enable_ec2 is true."
  }
}

variable "instance_type" {
  description = "EC2 instance type."
  type        = string
  default     = "t3.small"
}

variable "existing_instance_profile_name" {
  description = "Optional pre-existing IAM instance profile name if IAM creation is restricted."
  type        = string
  default     = ""
}

variable "bedrock_model_arns" {
  description = "Approved Bedrock foundation model or inference profile ARNs."
  type        = list(string)
  default = [
    "arn:aws:bedrock:*::foundation-model/amazon.nova-lite-v1:0",
    "arn:aws:bedrock:*:*:inference-profile/apac.amazon.nova-lite-v1:0"
  ]
}
