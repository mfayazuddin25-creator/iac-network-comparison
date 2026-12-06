import pulumi
import pulumi_aws as aws

provider = aws.Provider(
    "localstack",
    region="us-east-1",
    access_key="test",
    secret_key="test",
    skip_credentials_validation=True,
    skip_metadata_api_check=True,
    skip_requesting_account_id=True,
    endpoints=[aws.ProviderEndpointArgs(ec2="http://localhost:4566")],
)
opts = pulumi.ResourceOptions(provider=provider)

vpc = aws.ec2.Vpc("main", cidr_block="10.0.0.0/16", tags={"Name": "iac-vpc"}, opts=opts)

igw = aws.ec2.InternetGateway("igw", vpc_id=vpc.id, tags={"Name": "iac-igw"}, opts=opts)

public = aws.ec2.Subnet("public", vpc_id=vpc.id, cidr_block="10.0.1.0/24",
                        tags={"Name": "iac-public"}, opts=opts)

private = aws.ec2.Subnet("private", vpc_id=vpc.id, cidr_block="10.0.2.0/24",
                         tags={"Name": "iac-private"}, opts=opts)

rt = aws.ec2.RouteTable(
    "public",
    vpc_id=vpc.id,
    routes=[aws.ec2.RouteTableRouteArgs(cidr_block="0.0.0.0/0", gateway_id=igw.id)],
    tags={"Name": "iac-public-rt"},
    opts=opts,
)

aws.ec2.RouteTableAssociation("public", subnet_id=public.id, route_table_id=rt.id, opts=opts)

aws.ec2.SecurityGroup(
    "web",
    name="iac-sg",
    description="HTTP and SSH from inside the VPC only",
    vpc_id=vpc.id,
    ingress=[
        aws.ec2.SecurityGroupIngressArgs(description="HTTP from VPC", from_port=80, to_port=80,
                                         protocol="tcp", cidr_blocks=["10.0.0.0/16"]),
        aws.ec2.SecurityGroupIngressArgs(description="SSH from VPC", from_port=22, to_port=22,
                                         protocol="tcp", cidr_blocks=["10.0.0.0/16"]),
    ],
    egress=[aws.ec2.SecurityGroupEgressArgs(from_port=0, to_port=0, protocol="-1",
                                            cidr_blocks=["0.0.0.0/0"])],
    tags={"Name": "iac-sg"},
    opts=opts,
)

pulumi.export("vpc_id", vpc.id)
