from onepassword.client import Client, DesktopAuth


class OnePasswordConnector:
    @staticmethod
    async def get_secret(item_name: str, field_name: str, vault_name: str) -> str:
        client = await Client.authenticate(
            auth=DesktopAuth(account_name="QI Tech"),
            integration_name="Agent Swarm Integration",
            integration_version="v1.0.0",
        )
        return await client.secrets.resolve(f"op://{vault_name}/{item_name}/{field_name}")
