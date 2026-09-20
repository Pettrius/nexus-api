# Importa todos os models de tenant para que TenantBase.metadata enxergue
# todas as tabelas (usado pelo create_all no provisionamento e pelo Alembic).
import app.modules.ai.models  # noqa: F401
import app.modules.empresa.models  # noqa: F401
import app.modules.financeiros.models  # noqa: F401
import app.modules.pessoas.models  # noqa: F401
import app.modules.produtos.models  # noqa: F401
import app.modules.vendas.models  # noqa: F401
from app.database.tenant import TenantBase  # noqa: F401
