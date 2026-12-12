mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "956867427809"
      arn        = "arn:aws:iam::956867427809:user/mock"
      user_id    = "MOCKUSER"
    }
  }
}

run "disabled_by_default" {
  command = plan

  assert {
    condition     = length(aws_s3_bucket.documents) == 0
    error_message = "S3 bucket must not be planned when enable_s3=false."
  }

  assert {
    condition     = length(aws_instance.app) == 0
    error_message = "EC2 instance must not be planned when enable_ec2=false."
  }
}

run "private_encrypted_s3" {
  command = plan

  variables {
    enable_s3 = true
  }

  assert {
    condition     = aws_s3_bucket.documents[0].force_destroy == false
    error_message = "S3 force_destroy must remain false by default."
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.documents[0].block_public_acls == true
    error_message = "S3 must block all public ACLs."
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.documents[0].restrict_public_buckets == true
    error_message = "S3 must restrict public buckets."
  }
}

run "ec2_imdsv2_encrypted_no_public_ingress" {
  command = apply

  variables {
    enable_s3  = true
    enable_ec2 = true
    vpc_id     = "vpc-12345678"
    subnet_id  = "subnet-12345678"
    ami_id     = "ami-12345678"
  }

  assert {
    condition     = aws_instance.app[0].associate_public_ip_address == false
    error_message = "EC2 must not associate a public IP."
  }

  assert {
    condition     = aws_instance.app[0].metadata_options[0].http_tokens == "required"
    error_message = "EC2 must require IMDSv2."
  }

  assert {
    condition     = aws_instance.app[0].root_block_device[0].encrypted == true
    error_message = "EC2 root EBS volume must be encrypted."
  }

  assert {
    condition     = length(aws_security_group.app[0].ingress) == 0
    error_message = "EC2 security group must have zero public inbound rules."
  }
}
