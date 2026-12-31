# ![InKCre Extension Developer Toolkit](.github/banner.svg)

**English** · [简体中文](README.zh-CN.md)　 [![GitHub Actions](https://github.com/InKCre/ext-reg/actions/workflows/ci.yml/badge.svg)](https://github.com/InKCre/ext-reg/actions/workflows/ci.yml)

**Build an extension for [InKCre](https://github.com/InKCre).** Bring annotations from a reader into your personal knowledge base, or build a new view of the material already there.

[Developer toolkit](toolkit/README.md) · [Python runtime](runtimes/core-py) · [Web runtime](runtimes/web) · [Contribute](CONTRIBUTING.md)

## Start with a working example

- **Collect a new kind of material.** See how [Python extensions](https://github.com/InKCre/impl-py/tree/main/extensions) bring records into the shared knowledge base.
- **Make it useful in an app.** Explore [web extensions](https://github.com/InKCre/impl-ts/tree/main/extensions) that display saved records.

The public Extension Registry has been retired. Check the [publisher and distribution](https://github.com/InKCre/docs/blob/main/20-product-tdd/extension-release-and-installation.md#发布者与分发) and obtain packages from a trusted publisher.

## Develop and maintain

Follow the [contribution guide](CONTRIBUTING.md) for locked dependencies, checks and pull requests. Use the [local development guide](docs/40-deployment/local-development.md) to test with the [Python service](https://github.com/InKCre/impl-py) and a browser.

<details>
<summary>Maintaining older Registry deployments</summary>

[Compatibility](docs/30-unit-tdd/registry-control-plane.md) · [OpenAPI](contracts/openapi.json) · [Recovery](docs/40-deployment/production-registry.md) · [Legacy PR previews](docs/40-deployment/pull-request-previews.md)

</details>

[Documentation](docs/index.md) · [Coding agent instructions](AGENTS.md)
