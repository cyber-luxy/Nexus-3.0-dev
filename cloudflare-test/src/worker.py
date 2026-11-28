import asyncpg
from workers import Response, WorkerEntrypoint


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        hd = self.env.HYPERDRIVE

        connection = await asyncpg.connect(
            host=hd.host,
            port=int(hd.port),
            user=hd.user,
            password=hd.password,
            database=hd.database,
            ssl=False,
        )

        try:
            result = await connection.fetchval("SELECT 1")

            return Response.json({
                "message": "NEXUS - Conexão com Neon OK",
                "database_test": result,
                "connected": result == 1
            })
        finally:
            await connection.close()