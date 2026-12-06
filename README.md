# Comparing IaC Tools for Automated Network Deployment

This repository supports the INWK 6800 seminar report at Dalhousie University. It compares Terraform, OpenTofu, Ansible and Pulumi using the same reference network on LocalStack.

## Reference network

- VPC: `10.0.0.0/16`
- Public subnet: `10.0.1.0/24`
- Private subnet: `10.0.2.0/24`
- Internet gateway, public route table and route table association
- Security group allowing HTTP and SSH from inside the VPC only

## Repository structure

| Directory | Purpose |
|---|---|
| terraform/ | Terraform configuration and provider lock file |
| opentofu/ | OpenTofu configuration and provider lock file |
| ansible/ | Deployment and destruction playbooks |
| pulumi/ | Python infrastructure program and project configuration |
| scripts/ | Benchmark and chart generation |
| results/ | Original measurements, environment details and chart |

## Experimental environment

The recorded environment used Windows 11, Ubuntu 24.04.2 LTS under WSL2, Docker 27.5.1, Python 3.12.3, LocalStack 2026.11.2, Terraform 1.17.3, OpenTofu 1.13.11, ansible-core 2.21.7 and Pulumi 3.279.0. See `results/environment.txt` for details. Install the corresponding CLI tools and ensure they are on PATH.

## Reproduce the experiment

Use a dedicated disposable LocalStack environment only. The benchmark restarts the Docker container named `localstack` and creates and destroys the reference network. Do not use a production AWS account or a container holding important resources. The AWS credentials `test` are emulator placeholders, not real credentials.

1. From the repository root, create and activate the Python environment in Ubuntu/WSL2:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install boto3==1.44.19 awscli==1.46.3 awscli-local==0.23.0 ansible-core==2.21.7 pulumi==3.279.0 pulumi-aws==7.55.0 matplotlib==3.11.2
   ansible-galaxy collection install amazon.aws:11.5.1
   ```

2. Start a dedicated LocalStack container named `localstack`, with EC2 available at `http://localhost:4566`. Follow the [LocalStack setup documentation](https://docs.localstack.cloud/) for the recorded version and account requirements. The original environment required an account and auth token. Supply your own token privately through your shell; never commit it. Verify the container and health endpoint:

   ```bash
   docker ps
   curl http://localhost:4566/_localstack/health
   ```

3. Configure a fresh local Pulumi backend and stack (use `stack select dev` instead of `stack init dev` if it already exists):

   ```bash
   cd pulumi
   pulumi login --local
   pulumi stack init dev
   cd ..
   ```

   Supply any required Pulumi passphrase privately through the shell. The benchmark uses `PULUMI_CONFIG_PASSPHRASE` if set, otherwise an empty value for this disposable lab.

4. Back up the original `results/` directory before running the benchmark, because it overwrites the recorded CSV files and run information. The benchmark also regenerates Terraform and OpenTofu lock files during provider initialization. To repeat the recorded tool order, use the original seed:

   ```bash
   python scripts/benchmark.py --runs 5 --seed 747578
   python scripts/make_chart.py
   ```

   The benchmark performs one untimed warm-up per tool and five timed rounds. It verifies the VPC and subnet CIDRs after apply and checks VPC removal after destroy. Provider initialization time is recorded separately. The chart script is labelled for five runs.

## Recorded results

| Tool | Mean apply (s) | Mean destroy (s) |
|---|---:|---:|
| Terraform | 8.73 | 9.78 |
| OpenTofu | 8.45 | 10.16 |
| Ansible | 9.46 | 6.59 |
| Pulumi | 5.74 | 3.61 |

![Deployment time chart](results/deployment_times.png)

The measurements come from a local emulator and describe relative behaviour in this experimental environment, not production AWS performance. Ansible uses AWS CLI commands for route table operations because its native route table module encountered an emulator compatibility issue.

## Future work

Configuration drift, rollback, scalability, CI/CD policy validation and additional repetitions are planned, not completed in this repository.
