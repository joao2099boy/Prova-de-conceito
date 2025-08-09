## Pré-requisitos
Antes de executar o script, certifique-se de que você tem:

* Python 3.6 ou superior instalado.
* Um banco de dados PostgreSQL em execução.
* Uma chave de API da CoinCap.
* Um arquivo `.env` com as configurações.

## Configuração

1.  **Instale as dependências:**
    ```bash
    pip install python-dotenv requests psycopg2-binary
    ```

2.  **Crie um arquivo `.env` na raiz do projeto** e adicione suas variáveis de ambiente:
    ```ini
    # .env
    PG_URL="sua_url_de_conexao_com_o_postgresql"
    COINCAP_API_KEY="sua_chave_de_api_da_coincap"
    REQUEST_LIMIT_MINUTES=5
    ```

    * `PG_URL`: A URL de conexão com o seu banco de dados PostgreSQL.
    * `COINCAP_API_KEY`: Sua chave de API para autenticação na CoinCap.
    * `REQUEST_LIMIT_MINUTES`: O tempo de espera em minutos entre as requisições da API.

---

## Como o Script Funciona (Métodos)

O projeto segue a arquitetura de um processo ETL (Extract, Transform, Load - Extrair, Transformar, Carregar), dividido em funções com responsabilidade única.

### `conectar_postgres()`
* **Responsabilidade**: Estabelecer a conexão com o banco de dados PostgreSQL.
* **Detalhes**: Obtém a URL de conexão do arquivo `.env` para manter a segurança das credenciais.

### `extrair_dados(endpoint, LIMIT=4)`
* **Responsabilidade**: Fazer a requisição HTTP para a API CoinCap.
* **Detalhes**: Usa o `requests` para se comunicar com a API, passando o `endpoint` e um `LIMIT` para a quantidade de dados. A chave de API é enviada no cabeçalho da requisição.

### `tratar_dados_exchanges(dados_json)`
* **Responsabilidade**: Processar e limpar os dados das corretoras.
* **Detalhes**: Converte os valores de `volumeUsd` e `percentTotalVolume` de `string` para o tipo `Decimal`, garantindo a precisão numérica.

### `tratar_dados_assets(dados_json)`
* **Responsabilidade**: Processar e limpar os dados das criptomoedas.
* **Detalhes**: Similar ao método anterior, converte `priceUsd`, `changePercent24Hr` e `volumeUsd24Hr` para o tipo `Decimal` e formata o timestamp da API.

### `criar_tabelas(conn)`
* **Responsabilidade**: Criar a estrutura das tabelas no banco de dados.
* **Detalhes**: Garante que as tabelas `exchanges` e `assets` existam com as colunas e tipos de dados corretos. A coluna `Nome` de ambas as tabelas possui uma restrição `UNIQUE` para evitar registros duplicados.

### `inserir_ou_atualizar_dados(conn, tabela, dados)`
* **Responsabilidade**: Gerenciar o processo de **UPSERT** (Update ou Insert) no banco de dados.
* **Detalhes**: Para cada item, o método verifica se um registro com o mesmo `Nome` já existe. Se existir, ele atualiza os valores dinâmicos. Caso contrário, insere um novo registro.

### `main` (`if __name__ == "__main__":`)
* **Responsabilidade**: Orquestrar a execução de todo o processo.
* **Detalhes**: Este bloco principal define um loop infinito que executa o fluxo ETL (extrair, tratar, carregar) a cada `REQUEST_LIMIT_MINUTES`. Ele também inclui um tratamento de erros robusto para garantir que o script continue funcionando mesmo se houver falhas temporárias na API ou no banco de dados.

---

## Executando o Script

Para iniciar o processo de coleta de dados, basta executar o arquivo `main.py` no seu terminal:

```bash
python main.py