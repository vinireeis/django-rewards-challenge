# Decisões de Design e Implementação do Sistema de Recompensas

Este documento resume as decisões arquiteturais, de banco de dados, a estratégia de testes e as diretrizes de integração seguidas para implementar o **Sistema de Recompensas para Clientes**.

---

## Decisões de Design

### 1. Esquema do Banco de Dados

Optei por uma arquitetura híbrida de **Ledger (Livro-Razão) + Snapshot** para garantir auditoria completa de pontos, consistência forte e performance de consulta rápida.

*   **`CustomerRewardAccount` (Snapshot)**:
    *   Mantém os saldos consolidados de cada cliente (`total_points`, `lifetime_points_earned` e `lifetime_points_redeemed`), além do nível atual (`tier`) do cliente.
    *   Facilita respostas de baixíssima latência para consultas como `GET /api/rewards/customer/{email}/`.
    *   Garante integridade e auditoria pois seus valores são recalculados a partir da soma das transações no ledger.
*   **`RewardTransaction` (Ledger)**:
    *   Tabela de histórico imutável contendo todas as operações de ganho (`earned`), resgate (`redeemed`) ou ajuste (`adjustment`).
    *   Cada transação possui o número de pontos correspondente (positivo para ganhos, negativo para resgates).
    *   Possui chaves estrangeiras vinculadas à locação correspondente (`rental_id`) de forma opcional (fundamental para transações de resgate ou ajustes manuais).
    *   **Constraints do Banco de Dados**:
        *   `uniq_earned_tx_per_rental`: Evita dupla concessão de pontos para a mesma locação, garantindo idempotência técnica forte no banco de dados.
        *   `earned_tx_requires_rental`: Exige que transações de ganho de pontos estejam necessariamente associadas a uma locação válida.

### 2. Padrão Arquitetural

O código foi inteiramente isolado no app Django `rewards`, promovendo um desacoplamento limpo em relação ao app principal `rentals`.

*   **Separação de Responsabilidades (Domain Services)**:
    *   `RewardCalculatorService`: Classe de serviço pura com métodos estáticos focados unicamente nas regras matemáticas de cálculo de pontos, incluindo regras de duração, pontualidade, bônus por categoria de carro e o multiplicador dinâmico de tier com arredondamento correto.
    *   `RewardLedgerService`: Gerencia os fluxos transacionais de persistência de concessão de pontos, atuando de forma idempotente e atômica.
    *   `RewardRedemptionService`: Encapsula a lógica de negócio do resgate de pontos para aplicação de descontos em locações, validando regras de múltiplos de 100 pontos, mínimo de resgate, saldo suficiente e consistência da conta.
    *   `RewardExporterService`: Serviço desacoplado responsável por converter e estruturar o histórico de transações em formato de arquivo CSV para downloads.
*   **Segurança e Concorrência**:
    *   Utilizei `select_for_update()` nas operações sobre a conta do cliente para bloquear registros de forma pessimista durante as transações atômicas de ganho e resgate. Isso evita condições de corrida em concorrências intensas de resgate.

### 3. Integração

A integração com o fluxo de devolução de locação existente em `rentals/views.py` foi feita chamando o serviço `RewardLedgerService.grant_points_for_rental_return(rental)` imediatamente após a marcação de retorno com sucesso, de forma totalmente síncrona dentro da transação atômica.
*   **Retrocompatibilidade**: O endpoint `customer_rewards` e o de histórico mantêm formatos de campos consistentes e aceitam qualquer cliente válido, garantindo funcionamento de ponta a ponta com os fluxos antigos.

---

## 🛠️ Evolução do Desenvolvimento

O desenvolvimento foi executado de maneira incremental, seguindo a ordem natural de dependências do sistema para garantir estabilidade e testes a cada etapa:

*   **Isolamento do Ambiente (Git Worktree)**: Configuração de um ambiente de trabalho separado apontando para a branch `feature/rewards-system`, mantendo a branch `main` limpa e isolada de regressões.
*   **Ajustes de Custo no Rentals**: Correção na lógica de cálculo de preço e desconto de locações em `rentals/views.py`, e padronização da rota de criação do DRF.
*   **Esquema de Dados Inicial**: Desenho e criação dos modelos em `rewards/models.py`, aplicando constraints de banco de dados (`UniqueConstraint`, `CheckConstraint`) contra transações duplicadas de pontos na mesma locação.
*   **Serviço de Cálculo de Pontos**: Desenvolvimento isolado de toda a lógica matemática em `RewardCalculatorService`, facilitando testes unitários rápidos sem necessidade de acesso ao banco de dados.
*   **Mecanismo de Crédito Automático**: Integração transacional em `return_rental` garantindo que o acúmulo de pontos ocorra imediatamente no retorno da locação de forma idempotente e atômica.
*   **API de Consulta de Saldo**: Endpoint `GET /api/rewards/customer/{email}/` integrado ao DRF, tratando a auto-criação de contas para novos clientes de forma transparente.
*   **Auditoria de Histórico e Configuração Admin**: Implementação do endpoint de histórico de transações com serializers adequados, e configuração do Django Admin para acompanhamento operacional do sistema.
*   **Evolução Dinâmica de Tiers e Multiplicadores**: Implementação da atualização do nível do cliente (Bronze/Prata/Ouro) com base nos pontos totais acumulados ao longo da vida, aplicando os multiplicadores corretos (1.25x e 1.5x) nos ganhos subsequentes.
*   **Serviço de Resgate de Pontos**: Desenvolvimento do endpoint `/api/rewards/redemptions/` em `RewardRedemptionService`, aplicando bloqueios pessimistas (`select_for_update()`) para evitar condições de corrida em concorrência intensa.
*   **Exportação de Histórico (CSV)**: Desenvolvimento do endpoint de exportação de dados com conversão do histórico para download automático de arquivos CSV.
*   **Refatoração de Clean Code e Testes**: Limpeza completa de linting PEP 8 (0 erros no Flake8), documentação exaustiva com docstrings em todas as classes/métodos, centralização de testes na raiz em estilo funcional Pytest com fixtures, e aumento de cobertura para **100%** de linhas cobertas (44 testes).

---

## 🧪 Estratégia de Testes (Cobertura 100%)

A suíte de testes foi inteiramente modernizada para o padrão funcional do **Pytest**, utilizando fixtures centralizadas no arquivo `tests/conftest.py` para evitar código duplicado de setup. Todos os testes residem na pasta raiz `tests/`.

Os testes cobrem os seguintes cenários:
1.  **Testes de Calculadora (`test_rewards_calculator.py`)**: Validações detalhadas do cálculo de pontos base, adicionais diários de carros Standard/Premium, bônus de duração (7+ e 14+ dias), bônus de pontualidade e multiplicadores por nível (Bronze, Prata, Ouro).
2.  **Testes de Integração de Retorno (`test_rewards_integration_return.py`)**: Verifica se ao devolver uma locação os pontos são gerados automaticamente e se a idempotência bloqueia novas tentativas duplicadas.
3.  **Testes da API de Recompensas (`test_rewards_api.py`)**: Valida o saldo de saldo consolidado, cálculo dinâmico de `points_to_next_tier`, paginação/ordenação/filtragem no histórico de transações de pontos, e geração do arquivo CSV de exportação.
4.  **Testes de Resgate (`test_rewards_redemption.py`)**: Verifica restrições do fluxo `/redemptions/` (mínimo de 100 pontos, múltiplos de 100, saldo suficiente, locações inválidas, e-mails incorretos, pontos nulos ou negativos).
5.  **Testes de Modelos (`test_rewards_models.py`)**: Cobre as restrições (`Constraints`), integridade relacional de exclusão e métodos de representação textual dos modelos.

---

## Como Testar

### 1. Executar Migrações
```bash
python manage.py makemigrations rewards
python manage.py migrate
```

### 2. Executar Testes
```bash
pytest -v
```

### 3. Executar Teste Manual de Saldo e Histórico
```bash
# Consultar saldo do cliente
curl http://localhost:8000/api/rewards/customer/joao@example.com/

# Consultar histórico paginado com filtros
curl "http://localhost:8000/api/rewards/customer/joao@example.com/history/?page=1&page_size=5&type=earned"
```

### 4. Executar Teste Manual de Resgate
```bash
curl -X POST http://localhost:8000/api/rewards/redemptions/ \
  -H "Content-Type: application/json" \
  -d '{
    "rental_id": 1,
    "customer_email": "joao@example.com",
    "points_to_redeem": 200
  }'
```

### 5. Executar Exportação em CSV
```bash
curl http://localhost:8000/api/rewards/customer/joao@example.com/history/export/
```

---

## Suposições (Assumptions)

1.  **Arredondamento de Multiplicadores**: Adotei o arredondamento truncado para inteiro baixo (`int`), o que reproduz exatamente a amostragem dada na especificação onde 235 pontos com multiplicador Silver (1.25x) resultam em 293 pontos.
2.  **Relação de Resgate e Locação**: O resgate é opcionalmente associado a um ID de locação existente (`rental_id`) para auditar qual locação foi beneficiada com o desconto. Uma transação do tipo `redeemed` não requer que a locação já esteja finalizada para que o desconto seja registrado, mas requer associação válida com a locação informada na requisição de aplicação.
3.  **Tiers Baseados em Lifetime Earned**: Os níveis (Bronze, Prata, Ouro) mudam com base em `lifetime_points_earned` (pontos acumulados na vida) em vez do saldo atual líquido (`total_points`), o que impede o cliente de ser rebaixado ao resgatar pontos (padrão de programas de fidelidade modernos).

---

## Melhorias com Mais Tempo

*   **Notificações em Tempo Real**: Adição de disparos de sinais (Django Signals/Celery task) ou webhooks assíncronos ao mudar de nível ou realizar resgates de pontos.
*   **Resiliência contra Fraude**: Adicionar limites máximos diários de resgate por conta.

---

## Notas

*   Toda a implementação foi realizada dentro de um Git Worktree isolado, garantindo proteção completa da branch principal `main`.
*   O banco de dados SQLite local `db.sqlite3` é restaurado antes de commits para evitar versionamento de registros temporários gerados em testes manuais.
