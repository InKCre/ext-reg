# InKCre extension tools

**English** · [简体中文](README.zh-CN.md)

**Package and publish an extension that brings a new source into InKCre.**

[InKCre](https://github.com/InKCre) is a self-hosted library for searching saved articles, email, bookmarks and notes. If it can't collect from a service you use, you can write an extension for it. This repository has the `inkcre-ext` command line tool for preparing the release.

1. Learn how to [write a source extension](https://inkcre.dev/developer/ecosystem/source-extension).
2. Look at a real one, such as [RSS](https://github.com/InKCre/impl-py/tree/main/extensions/rss).
3. Package it with the [extension toolkit](toolkit/README.md).

**Looking for extensions to install?** Don't look here. InKCre's public registry has been shut down, and extensions now come from their authors' own repositories. The [extension guide](https://inkcre.dev/guide/extensions) explains how to install one.

## What else is here

The code of the old registry is kept for anyone who still depends on its formats: [release history and compatibility](docs/30-unit-tdd/registry-control-plane.md), [OpenAPI](contracts/openapi.json) and [local development](docs/40-deployment/local-development.md).

[Documentation](docs/index.md) · [Contributing](CONTRIBUTING.md) · [AGPL-3.0](LICENSE)
