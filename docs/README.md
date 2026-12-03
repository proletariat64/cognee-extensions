# Development design

Each extension owns its package and tests. The workspace shares Python 3.12
and development tools. The Yuque connector will use the installed CLI as
its source interface. The LLM extension will use supported OpenAI authentication
and API interfaces. Connector and provider implementation contracts are pending.
