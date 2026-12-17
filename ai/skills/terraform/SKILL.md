---
name: terraform
description: Terraform / OpenTofu authoring (HCL). Use when editing `*.tf`/`*.tofu`/`terraform.tfvars`, files under `terraform/` or `environments/`, or for prompts about providers, modules, state, plan/apply, the `tofu` CLI. Defaults to `tofu`. Holds the user's choices and the checks to run; every version comes from the registry.
---

# Terraform / OpenTofu

Terraform and OpenTofu are one language with two implementations that differ on a few features. The user's default is OpenTofu (`tofu`); Terraform appears only where a project or employer mandates it. Find out which one a project uses (the pinned version file, the lock file's registry host, the CI setup) before reaching for a feature only one of them has.

This skill holds the user's choices among valid options and the checks to run. Current syntax and which release has which feature come from the docs of the implementation in use. A project's own conventions win over the choices here.

## Versions

Every version you write comes from the registry or the release page when you write it, never from memory (the `facts-first` rule). That covers `required_version`, each provider, each registry module and each CI action. Say which versions you chose and where you looked.

| Where | Choice |
|---|---|
| Providers in an environment | A pessimistic constraint (`~>`) on the current stable minor, with `.terraform.lock.hcl` committed. Bump on purpose with `tofu init -upgrade` |
| Providers in a reusable module | `source` only, no `version`: the calling environment pins it |
| `required_version` | A lower bound: the oldest release with the features the code uses |
| The CLI itself | Pinned per repo with `tenv` in a committed `.opentofu-version` or `.terraform-version`, which CI reads too |
| Module sources | A tag or commit, never a branch. A registry module pins its minor; read its changelog before bumping |

## Choices

| Concern | Choice |
|---|---|
| Environments | One directory per environment (`environments/<cloud>/<env>/`), composed from small modules. Workspaces only for short-lived parallel state such as per-PR previews |
| Backend | S3 with its native lock file (`use_lockfile`), no DynamoDB table; the equivalent on other clouds |
| Secrets | Never in committed `*.tfvars` and never plaintext in state. Pull them from a secrets manager at plan time. Protect state with OpenTofu state encryption, or with ephemeral values and write-only arguments on Terraform |
| Iteration | `for_each` keyed by a stable name. `count` only for a zero-or-one toggle |
| Refactors | In code, where a reviewer sees them: `moved`, `import` and `removed` blocks. State commands only when no block can express the change |
| Providers | Configured by the caller and passed in; a module never has its own `provider` block |
| Validation | `validation` on variables at the boundary, `precondition`/`postcondition` for resource invariants, `check` blocks for drift |
| Lifecycle | `prevent_destroy` on stateful resources (databases, buckets with data, keys); `create_before_destroy` where replacement can't mean downtime |
| Cross-stack data | Provider data sources (an SSM parameter, for example) over `terraform_remote_state` |
| Tests | `tofu test` with a plan-mode run for a reused module with real logic. Plain resource wiring is verified with `plan` (the `done-means-verified` rule) |
| Docs | `terraform-docs` generates each module's `README.md` |
| Names | `snake_case`; don't repeat the resource type (`aws_instance.web`); `main` when there is only one; a module instance is named for its role (`module.bastion`) |

## Layout

```
terraform/
├── modules/<module_name>/         # versions.tf, variables.tf, main.tf, outputs.tf, README.md, tests/
└── environments/<cloud>/<env>/    # versions.tf, backend.tf, providers.tf, variables.tf, main.tf, outputs.tf
```

## Before calling it done

This applies the `done-means-verified` rule to HCL:

1. `tofu fmt -recursive`, `tofu validate` and `tflint` pass, with `terraform` in place of `tofu` where the project uses it.
2. `tofu plan` runs in each environment you touched and shows the changes you meant and no others. Without credentials for a plan, say so: that is "not verified".
3. `trivy config` reports nothing new, where the project runs it.
