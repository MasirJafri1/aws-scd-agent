locals {
  create_iam_role = var.enable_ec2 && length(trimspace(var.existing_instance_profile_name)) == 0
  s3_statements = var.enable_s3 ? [
    {
      Sid    = "ScopedS3Documents"
      Effect = "Allow"
      Action = [
        "s3:GetObject",
        "s3:PutObject",
        "s3:ListBucket"
      ]
      Resource = [
        aws_s3_bucket.documents[0].arn,
        "${aws_s3_bucket.documents[0].arn}/${local.clean_prefix}/*"
      ]
    }
  ] : []
}

resource "aws_iam_role" "app" {
  count = local.create_iam_role ? 1 : 0
  name  = "${var.project_name}-ec2-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Action    = "sts:AssumeRole"
        Principal = { Service = "ec2.amazonaws.com" }
      }
    ]
  })
  tags = local.common_tags
}

resource "aws_iam_role_policy_attachment" "ssm" {
  count      = local.create_iam_role ? 1 : 0
  role       = aws_iam_role.app[0].name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "scoped_app" {
  count = local.create_iam_role ? 1 : 0
  name  = "${var.project_name}-scoped-policy"
  role  = aws_iam_role.app[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [
        {
          Sid    = "ScopedBedrockInvoke"
          Effect = "Allow"
          Action = [
            "bedrock:InvokeModel",
            "bedrock:InvokeModelWithResponseStream"
          ]
          Resource = var.bedrock_model_arns
        }
      ],
      local.s3_statements
    )
  })
}

resource "aws_iam_instance_profile" "app" {
  count = local.create_iam_role ? 1 : 0
  name  = "${var.project_name}-instance-profile"
  role  = aws_iam_role.app[0].name
}
