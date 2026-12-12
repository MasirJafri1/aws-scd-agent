output "aws_region" {
  description = "Configured AWS region."
  value       = var.aws_region
}

output "s3_bucket_name" {
  description = "Private document bucket name (null when enable_s3=false)."
  value       = var.enable_s3 ? aws_s3_bucket.documents[0].bucket : null
}

output "ec2_instance_id" {
  description = "EC2 instance ID (null when enable_ec2=false)."
  value       = var.enable_ec2 ? aws_instance.app[0].id : null
}

output "ssm_port_forward_command" {
  description = "SSM port forwarding command to access Streamlit locally."
  value = (
    var.enable_ec2
    ? "aws ssm start-session --target ${aws_instance.app[0].id} --document-name AWS-StartPortForwardingSession --parameters '{\"portNumber\":[\"8501\"],\"localPortNumber\":[\"8501\"]}'"
    : "EC2 disabled (local mode)."
  )
}
