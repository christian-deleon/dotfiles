---
name: ansible
description: Ansible playbook, role, collection and inventory authoring. Use when editing files under `playbooks/`, `roles/`, `inventories/`, `group_vars/`, `molecule/`, `ansible.cfg`, or for prompts about `ansible-playbook`, `ansible-vault`, `ansible-lint`, Molecule. Holds the user's choices and the lint gate that enforces fully qualified module names.
---

# Ansible

A play declares state; it is not a script. Every task has to pass one test: run it twice and the second run reports zero changes.

This skill holds the user's choices among valid options and the checks to run. Current syntax, module names and deprecations come from the Ansible docs, and every version you write (`ansible-core`, a collection, an image) from Ansible Galaxy or the release page when you write it (the `facts-first` rule). A project's own conventions and lint config win over the choices here.

## Choices

| Concern | Choice |
|---|---|
| Module names | Fully qualified collection names always: `ansible.builtin.copy`, never `copy` |
| Distribution | `ansible-core` plus collections pinned in `requirements.yml` and installed with `ansible-galaxy collection install -r requirements.yml`. Not the `ansible` umbrella package, and never `pip install` a collection |
| Lint | `ansible-lint` with `profile: production` in `.ansible-lint`. Fix findings; a skip needs a recorded reason |
| Role tests | Molecule with the rootless `podman` driver, a `default` scenario per role, `pytest-testinfra` as verifier |
| Execution | `ansible-navigator` with an execution environment built by `ansible-builder` for production; plain `ansible-playbook` for dev |
| Inventory | YAML, one directory per environment under `inventories/<env>/`, each with its own `group_vars/` and `host_vars/`. Dynamic plugin sources first and a `constructed` plugin last; numeric filename prefixes set the order |
| Role inputs | In `defaults/main.yml`, validated by `meta/argument_specs.yml` rather than a runtime `assert`. `vars/main.yml` holds internal constants only |
| Names | Roles in `snake_case`. Public role variables carry the role name as prefix (`k3s_disable_ipv6`), internal ones a double underscore (`__k3s_state`). Every play, task, block and handler has an imperative `name:` |
| Secrets | An external store at run time (1Password, HashiCorp Vault, AWS Secrets Manager). `ansible-vault` for what must live in the repo, with the vault password fetched by a script and never committed. `no_log: true` on every task that touches a secret |
| Tasks | A module over `command`/`shell`; when shelling out is the only way, set `changed_when`. Read state with read-only modules so `--check` stays honest. `failed_when` or `block`/`rescue` instead of `ignore_errors` |
| Plays | One concern per play, and `roles:` or `tasks:`, not both |

## Layout

```
ansible/
├── ansible.cfg
├── requirements.yml
├── .ansible-lint
├── execution-environment.yml
├── inventories/<env>/        # sources, group_vars/, host_vars/
├── playbooks/site.yml        # entry point; imports the topic playbooks
└── roles/<role_name>/        # defaults, vars, tasks, handlers, templates, meta, molecule
```

## Before calling it done

This applies the `done-means-verified` rule to Ansible:

1. `ansible-lint` passes under the `production` profile (`uvx ansible-lint` when it isn't installed). Only that profile checks for fully qualified module names; the lower ones pass bare names. When the project has no `.ansible-lint`, run with `--profile production` and tell the user the config is missing.
2. `ansible-playbook --syntax-check` passes on every playbook you touched.
3. For a role with a Molecule scenario, `molecule test` passes, including a second converge that changes nothing.
