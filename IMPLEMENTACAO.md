# Decisões de Design e Implementação do Sistema de Recompensas

Este documento resume as decisões arquiteturais, de banco de dados, a estratégia de testes e as diretrizes de integração seguidas para implementar o **Sistema de Recompensas para Clientes**.

---

## Suas Decisões de Design

### 1. Esquema do Banco de Dados

Escolhemos uma arquitetura híbrida de **Ledger (Livro-Razão) + Snapshot** para garantir auditoria completa de pontos, consistência forte e performance de consulta rápida.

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

### 2. Arquitetura

O código foi inteiramente isolado no app Django `rewards`, promovendo um desacoplamento limpo em relação ao app principal `rentals`.

*   **Separação de Responsabilidades (Domain Services)**:
    *   `RewardCalculatorService`: Classe de serviço pura com métodos estáticos focados unicamente nas regras matemáticas de cálculo de pontos, incluindo regras de duração, pontualidade, bônus por categoria de carro e o multiplicador dinâmico de tier com arredondamento correto.
    *   `RewardLedgerService`: Gerencia os fluxos transacionais de persistência de concessão de pontos, atuando de forma idempotente e atômica.
    *   `RewardRedemptionService`: Encapsula a lógica de negócio do resgate de pontos para aplicação de descontos em locações, validando regras de múltiplos de 100 pontos, mínimo de resgate, saldo suficiente e consistência da conta.
*   **Segurança e Concorrência**:
    *   Usamos `select_for_update()` nas operações sobre a conta do cliente para bloquear registros de forma pessimista durante as transações atômicas de ganho e resgate. Isso evita condições de corrida em concorrências intensas de resgate.

### 3. Abordagem de Integração

A integração com o fluxo de devolução de locação existente em `rentals/views.py` foi feita chamando o serviço `RewardLedgerService.grant_points_for_rental_return(rental)` imediatamente após a marcação de retorno com sucesso, de forma totalmente síncrona dentro da transação atômica.
*   **Retrocompatibilidade**: O endpoint `customer_rewards` e o de histórico mantêm formatos de campos consistentes e aceitam qualquer cliente válido, garantindo funcionamento de ponta a ponta com os fluxos antigos.

---

## 🛠️ Evolução do Desenvolvimento e Decisões por Tarefa (Tasks 0-9)

Abaixo está o registro detalhado de todas as decisões tomadas durante a execução do roteiro de desenvolvimento, partindo do baseline até a entrega final:

### Task 0: Preparação de Branch e Baseline
*   **Decisão**: Criar um **Git Worktree** isolado apontando para a branch `feature/rewards-system`, permitindo manter a branch `main` limpa e intocada.
*   **Resultado**: Estabelecemos o baseline inicial rodando a suíte de testes existente do app `rentals` e garantindo que nenhuma alteração local afetasse o repositório principal de trabalho do usuário.

### Task 1: Estabilizar Base Existente
*   **Decisão**: O cálculo de custo original do `rentals/views.py` possuía pequenas incoerências no uso de diárias. Corrigimos a lógica para computar rigorosamente `total_cost = car.daily_rate * days` aplicando os descontos progressivos (5% para 3+ dias, 10% para 7+ dias).
*   **Resultado**: Padronização da rota de criação do DRF para aceitar com consistência a URL com barra final (`/api/rentals/create/`), garantindo compatibilidade com toda a documentação da API.

### Task 2: Criação do App `rewards` com Schema Ledger + Snapshot
*   **Decisão**: Projetar os modelos em `rewards/models.py`. Optamos por indexar o campo `customer_email` para otimização de consultas e aplicar constraints no banco de dados (`UniqueConstraint` e `CheckConstraint` em `RewardTransaction`).
*   **Resultado**: Garantimos em nível de banco de dados que uma locação nunca receba transações duplicadas de acúmulo de pontos (evitando dupla contagem acidental de pontos).

### Task 3: Implementar Calculadora de Pontos (Regras Mandatórias)
*   **Decisão**: Isolar todas as regras matemáticas brutas em `RewardCalculatorService`. A calculadora foi projetada de forma pura, livre de acessos ou persistências diretas em banco de dados, facilitando a realização de testes unitários rápidos.
*   **Resultado**: Implementamos com rigor a matemática:
    *   Base: 10 pontos por dia.
    *   Bônus por categoria de diária: Standard (diária R$300-R$499) ganha +5 pontos/dia; Premium (diária R$500+) ganha +10 pontos/dia.
    *   Bônus por duração: 7+ dias ganha +50 pontos; 14+ dias ganha +150 pontos.
    *   Pontualidade: Devolução na data ou antes ganha +25 pontos adicionais.

### Task 4: Concessão Automática de Pontos no Retorno
*   **Decisão**: Integrar síncronamente no final de `return_rental` (em `rentals/views.py`). O fluxo é executado dentro do bloco de transação do Django, garantindo que o carro seja marcado como disponível e os pontos creditados de forma atômica (tudo ou nada).
*   **Resultado**: Caso ocorra alguma falha no crédito dos pontos, a devolução é desfeita (rollback) para manter a integridade total do sistema.

### Task 5: Endpoint de Consulta de Saldo de Recompensas
*   **Decisão**: Criar o endpoint `GET /api/rewards/customer/{customer_email}/`. Se o cliente for novo e não possuir conta de recompensas ainda, o sistema automaticamente cria a conta com saldo zero e tier Bronze (`get_or_create`), retornando HTTP 200 de forma amigável em vez de levantar erros HTTP 404.
*   **Resultado**: Retorno limpo e consistente com os dados consolidados do cliente.

### Task 6: Histórico de Transações, Tiers Dinâmicos e Admin
*   **Decisão 1 (Histórico)**: Implementar `GET /api/rewards/customer/{customer_email}/history/` usando um serializador dedicado com formatação de data ISO-8601 explícita.
*   **Decisão 2 (Tiers Dinâmicos)**: Atualizar de forma transparente o nível do cliente (`Bronze`, `Prata` ou `Ouro`) na própria concessão de pontos, baseando-se em `lifetime_points_earned`.
*   **Decisão 3 (Django Admin)**: Configurar um painel elegante de administração para auditorias operacionais rápidas de saldos e transações de pontos.

### Task 7: Resgate de Pontos, Multiplicadores e Paginação
*   **Decisão 1 (Resgate)**: Implementar `POST /api/rewards/apply/` em `RewardRedemptionService` envelopado em transação atômica com `select_for_update()` para evitar condições de corrida (Double Spending). Enforcamos resgate mínimo e múltiplos de 100 pontos.
*   **Decisão 2 (Multiplicadores)**: Prata multiplica ganhos em 1.25x e Ouro em 1.5x. O multiplicador é aplicado sobre o cálculo base final e truncado (`int`) para baixo, respeitando os cenários da documentação (235 pontos x 1.25 = 293 pontos).
*   **Decisão 3 (Paginação & Filtros)**: Adicionar paginação amigável e filtragem de transações por tipo (`earned` ou `redeemed`) no histórico de pontos do cliente.

### Task 8: Consolidação e Testes de Regressão
*   **Decisão**: Rodar toda a suíte de testes agregada (25 testes) utilizando o interpretador virtual Python local (`.venv/bin/python manage.py test`).
*   **Resultado**: Correção de uma asserção de teste que previa pontos incorretamente por desconsiderar a transição automática do multiplicador Prata para a segunda locação (o sistema de multiplicador de tiers está funcionando perfeitamente!). Garantimos 100% de sucesso nos testes.

### Task 9: Preparação de Submissão e Commits
*   **Decisão**: Limpeza de dados temporários e commit semântico incremental dividindo feature (`feat`) e documentação (`docs`) em Conventional Commits.

---

## Estratégia de Testes

Os testes cobrem exaustivamente todas as regras e casos extremos:
1.  **Testes de Calculadora (`test_rewards_calculator.py`)**: Validações detalhadas do cálculo de pontos base, adicionais diários de carros Standard/Premium, bônus de duração (7+ e 14+ dias), bônus de pontualidade e multiplicadores por nível (Bronze, Prata, Ouro).
2.  **Testes de Integração de Retorno (`test_rewards_integration_return.py`)**: Verifica se ao devolver uma locação os pontos são gerados automaticamente e se a idempotência bloqueia novas tentativas duplicadas.
3.  **Testes da API de Recompensas (`test_rewards_api.py`)**: Valida o saldo consolidado, cálculo dinâmico de `points_to_next_tier`, listagem ordenada do histórico e transição dinâmica de categorias (Bronze -> Prata -> Ouro) com base em pontos totais ganhos ao longo da vida.
4.  **Testes de Resgate (`test_rewards_redemption.py`)**: Verifica restrições do fluxo `apply/` (mínimo de 100 pontos, múltiplos de 100, saldo suficiente, locações inválidas ou de e-mails incorretos).

---

## Como Testar

### 1. Executar Migrações
```bash
python manage.py makemigrations rewards
python manage.py migrate
```

### 2. Executar Testes
```bash
pytest rewards -v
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
curl -X POST http://localhost:8000/api/rewards/apply/ \
  -H "Content-Type: application/json" \
  -d '{
    "rental_id": 1,
    "customer_email": "joao@example.com",
    "points_to_redeem": 200
  }'
```

---

## Suposições (assumptions) Feitas

1.  **Arredondamento de Multiplicadores**: Supomos arredondamento truncado para inteiro baixo (`int`), o que reproduz exatamente a amostragem dada na especificação onde 235 pontos com multiplicador Silver (1.25x) resultam em 293 pontos.
2.  **Relação de Resgate e Locação**: O resgate é opcionalmente associado a um ID de locação existente (`rental_id`) para auditar qual locação foi beneficiada com o desconto. Uma transação do tipo `redeemed` não requer que a locação já esteja finalizada para que o desconto seja registrado, mas requer associação válida com a locação informada na requisição de aplicação.
3.  **Tiers Baseados em Lifetime Earned**: Os níveis (Bronze, Prata, Ouro) mudam com base em `lifetime_points_earned` (pontos acumulados na vida) em vez do saldo atual líquido (`total_points`), o que impede o cliente de ser rebaixado ao resgatar pontos (padrão de programas de fidelidade modernos).

---

## O Que Eu Melhoraria Com Mais Tempo

*   **Notificações em Tempo Real**: Adição de disparos de sinais (Django Signals) ou webhooks assíncronos ao mudar de nível ou realizar resgates de pontos.
*   **Exportação do Histórico**: Implementar endpoints específicos para download de extrato em PDF/CSV.
*   **Resiliência contra Fraude**: Adicionar limites máximos diários de resgate por conta.

---

## Notas

*   Toda a implementação foi realizada dentro de um Git Worktree isolado, garantindo proteção completa da branch principal `main`.
*   O banco de dados SQLite local `db.sqlite3` é restaurado antes de commits para evitar versionamento de registros temporários gerados em testes manuais.
