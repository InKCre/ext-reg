# InKCre Extension Registry

The public control plane and native Distribution host for InKCre Extensions — owns Extension identity, the strict-SemVer Release lifecycle, publisher authority, and typed associations to normal Python packages and Module Federation Remotes.

`ext-reg` 是 InKCre 扩展的公共注册中心——负责扩展身份、Release 生命周期、发布者权威，以及 Python 包 / Module Federation Remote 的原生关联。

The public Registry at [registry.inkcre.dev](https://registry.inkcre.dev) exposes an Extension catalog and publisher tooling. Python consumers use the Simple Repository API. Browser consumers use the producer's native `mf-manifest.json`. The info-base owns deployment Extension identity and each Peer owns its exact distribution selection and enablement intent.

Production runs the CPython Registry service on Heroku, with Neon PostgreSQL for metadata and private R2 storage for uploaded objects. See the [production runbook](docs/40-deployment/production-registry.md).

## Quickstart

### Publish or inspect Extensions

The independent `inkcre-extension-toolkit` developer/CD distribution exposes `inkcre-ext` for inspecting native artifacts, publishing Releases, and building deterministic static preview facades:

```bash
python -m pip install 'inkcre-extension-toolkit[cli] @ https://github.com/InKCre/ext-reg/releases/download/toolkit-v0.5.0/inkcre_extension_toolkit-0.5.0-py3-none-any.whl'
inkcre-ext --help
```

See the [GitHub Releases](https://github.com/InKCre/ext-reg/releases) for Toolkit wheel versions.

### Develop locally

Use the [pinned PDM and pnpm setup](CONTRIBUTING.md) before running `pnpm check`. The [local development guide](docs/40-deployment/local-development.md) covers disposable PostgreSQL, migrations, and starting the service.

## Documentation

- [Documentation index](docs/index.md)
- [Agent operating guide](AGENTS.md)
- [Local unit design](docs/30-unit-tdd/README.md)
- [Deployment and runtime](docs/40-deployment/README.md)
- Shared product truth Hub: [`InKCre/docs`](https://github.com/InKCre/docs)
