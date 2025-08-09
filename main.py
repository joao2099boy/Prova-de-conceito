import os  # Módulo para interagir com o sistema operacional (ex: variáveis de ambiente)
import requests  # Biblioteca para fazer requisições HTTP a APIs externas
import psycopg2  # Biblioteca para conectar e interagir com o banco de dados PostgreSQL
from dotenv import load_dotenv  # Ajuda a carregar variáveis de ambiente de um arquivo .env
from datetime import datetime  # Usado para trabalhar com datas e horas
from decimal import Decimal, InvalidOperation  # Importa a classe Decimal para alta precisão em cálculos financeiros e tratamento de erros
import time  # Módulo para pausar a execução do script (delay)

# --- Configuração Inicial ---
# Carrega as variáveis de ambiente do arquivo .env.
# Isso é uma prática de segurança essencial para não expor chaves de API e senhas no código.
load_dotenv()

# --- Funções de Conexão e Extração de Dados ---

def conectar_postgres():
    """
    Estabelece uma conexão com o banco de dados PostgreSQL Local
    usando parâmetros como host, nome do banco, usuário e senha.
    """
    # Retorna uma nova conexão usando os parâmetros do .env
    return psycopg2.connect(
        host=os.getenv("PG_HOST"),
        port=os.getenv("PG_PORT"),
        dbname=os.getenv("PG_DATABASE"),
        user=os.getenv("PG_USER"),
        password=os.getenv("PG_PASSWORD")
    )

def extrair_dados(endpoint, LIMIT=4):
    """
    Faz uma requisição GET para a API CoinCap para extrair dados.

    Args:
        endpoint (str): O nome do endpoint da API (ex: 'exchanges', 'assets').
        LIMIT (int): O número de registros a serem retornados pela API.

    Returns:
        dict: Os dados da resposta da API em formato JSON.
    
    Raises:
        ValueError: Se a chave da API não for encontrada no arquivo .env.
        Exception: Se houver um erro na requisição HTTP.
    """
    api_key = os.getenv('COINCAP_API_KEY')
    if not api_key:
        raise ValueError("API key não encontrada. Verifique o arquivo .env")

    # Monta a URL completa para a requisição com o endpoint e o limite
    url = f"https://rest.coincap.io/v3/{endpoint}?limit={LIMIT}"
    # Adiciona a chave da API ao cabeçalho da requisição para autenticação
    headers = {'Authorization': f'Bearer {api_key}'}
    resposta = requests.get(url, headers=headers)

    # Verifica se a requisição foi bem-sucedida (código de status 200)
    if resposta.status_code == 200:
        return resposta.json()
    else:
        raise Exception(f"Erro na API: {resposta.status_code}")

# --- Funções de Transformação de Dados (ETL) ---

def tratar_dados_exchanges(dados_json):
    """
    Processa os dados brutos de exchanges da API.
    A função formata os dados e converte valores numéricos para o tipo Decimal,
    garantindo alta precisão para dados financeiros.
    """
    lista = []
    # Gera um timestamp no momento da busca para registrar a data da coleta
    timestamp_busca = datetime.now().isoformat()
    for ativo in dados_json['data']:
        try:
            lista.append({
                "Nome": ativo['name'],
                # Converte o volume de string para Decimal. Usa None se o valor for nulo.
                "VolumeUSD": Decimal(ativo['volumeUsd']) if ativo['volumeUsd'] else None,
                "Percentual": Decimal(ativo['percentTotalVolume']) if ativo['percentTotalVolume'] else None,
                "Data": timestamp_busca
            })
        except (ValueError, InvalidOperation) as e:
            # Caso a conversão falhe (ex: valor não é um número), imprime um erro e ignora o item
            print(f"Erro ao converter dados de exchange: {ativo['name']}. Erro: {e}")
            continue
    return lista

def tratar_dados_assets(dados_json):
    """
    Processa os dados brutos de ativos (moedas) da API.
    Converte os valores de preço, percentual e volume para Decimal.
    """
    lista = []
    # A API retorna um timestamp em milissegundos, que é convertido para o formato de data ISO
    timestamp_api = datetime.fromtimestamp(dados_json.get('timestamp') / 1000).isoformat()
    for ativo in dados_json['data']:
        try:
            lista.append({
                "Nome": ativo['name'],
                "Sigla": ativo['symbol'],
                "Preco": Decimal(ativo['priceUsd']) if ativo['priceUsd'] else None,
                "Percentual": Decimal(ativo['changePercent24Hr']) if ativo['changePercent24Hr'] else None,
                "Volume": Decimal(ativo['volumeUsd24Hr']) if ativo['volumeUsd24Hr'] else None,
                "Data": timestamp_api
            })
        except (ValueError, InvalidOperation) as e:
            print(f"Erro ao converter dados de ativo: {ativo['name']}. Erro: {e}")
            continue
    return lista

# --- Funções de Carregamento (Loading) para o Banco de Dados ---

def criar_tabelas(conn):
    """
    Cria as tabelas 'exchanges' e 'assets' no PostgreSQL, caso ainda não existam.
    As colunas numéricas são do tipo NUMERIC para armazenar valores com precisão.
    A restrição UNIQUE na coluna 'Nome' garante que não haverá registros duplicados.
    """
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS exchanges (
            id SERIAL PRIMARY KEY,
            Nome TEXT UNIQUE,  -- 'UNIQUE' garante que cada exchange seja única pelo nome
            VolumeUSD NUMERIC,  -- Tipo ideal para armazenar valores monetários e decimais
            Percentual NUMERIC,
            Data TEXT
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS assets (
            id SERIAL PRIMARY KEY,
            Nome TEXT UNIQUE,  -- 'UNIQUE' garante que cada ativo seja único pelo nome
            Sigla TEXT,
            Preco NUMERIC,
            Percentual NUMERIC,
            Volume NUMERIC,
            Data TEXT
        );
    """)
    conn.commit()  # Confirma as alterações no banco de dados
    cursor.close()

def inserir_ou_atualizar_dados(conn, tabela, dados):
    """
    Implementa a lógica de UPSERT (Update ou Insert).
    Verifica se um registro já existe (baseado no 'Nome') e, se sim, o atualiza.
    Caso contrário, insere um novo registro.
    """
    cursor = conn.cursor()
    for item in dados:
        if tabela == "exchanges":
            # Procura um registro existente pelo nome da exchange
            cursor.execute("SELECT id FROM exchanges WHERE Nome = %s", (item['Nome'],))
            resultado = cursor.fetchone()
            if resultado:
                # Se o registro existe, atualiza os dados dinâmicos
                print(f"Atualizando registro de exchange: {item['Nome']} com VolumeUSD: {item['VolumeUSD']}")
                cursor.execute("""
                    UPDATE exchanges SET VolumeUSD = %s, Percentual = %s, Data = %s
                    WHERE id = %s
                """, (item['VolumeUSD'], item['Percentual'], item['Data'], resultado[0]))
            else:
                # Se não existe, insere um novo registro
                print(f"Inserindo novo registro de exchange: {item['Nome']}")
                cursor.execute("""
                    INSERT INTO exchanges (Nome, VolumeUSD, Percentual, Data)
                    VALUES (%s, %s, %s, %s)
                """, (item['Nome'], item['VolumeUSD'], item['Percentual'], item['Data']))
        elif tabela == "assets":
            # Procura um registro existente pelo nome do ativo
            cursor.execute("SELECT id FROM assets WHERE Nome = %s", (item['Nome'],))
            resultado = cursor.fetchone()
            if resultado:
                # Se o registro existe, atualiza os dados dinâmicos
                print(f"Atualizando registro de ativo: {item['Nome']} com Preço: {item['Preco']}")
                cursor.execute("""
                    UPDATE assets SET Sigla = %s, Preco = %s, Percentual = %s, Volume = %s, Data = %s
                    WHERE id = %s
                """, (item['Sigla'], item['Preco'], item['Percentual'], item['Volume'], item['Data'], resultado[0]))
            else:
                # Se não existe, insere um novo registro
                print(f"Inserindo novo registro de ativo: {item['Nome']}")
                cursor.execute("""
                    INSERT INTO assets (Nome, Sigla, Preco, Percentual, Volume, Data)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (item['Nome'], item['Sigla'], item['Preco'], item['Percentual'], item['Volume'], item['Data']))
    conn.commit()
    cursor.close()

# --- Bloco de Execução Principal ---

# Este bloco de código só é executado quando o script é rodado diretamente.
if __name__ == "__main__":
    try:
        # Define o tempo de espera entre as requisições, obtendo o valor do .env
        request_limit_minutes = int(os.getenv("REQUEST_LIMIT_MINUTES", 5))
        request_limit_seconds = request_limit_minutes * 60

        # Loop infinito para que o script execute a cada 'X' minutos
        while True:
            try:
                # 1. Conecta ao banco de dados e garante que as tabelas existem
                conn = conectar_postgres()
                criar_tabelas(conn)

                # 2. Processo para Exchanges: Extrai, Trata e Carrega (ETL)
                print("--- Extraindo e tratando dados de Exchanges ---")
                dados_exchanges_json = extrair_dados('exchanges', LIMIT=5)
                dados_tratados_exchanges = tratar_dados_exchanges(dados_exchanges_json)
                inserir_ou_atualizar_dados(conn, "exchanges", dados_tratados_exchanges)

                # 3. Processo para Ativos: Extrai, Trata e Carrega (ETL)
                print("\n--- Extraindo e tratando dados de Ativos (Moedas) ---")
                dados_assets_json = extrair_dados('assets', LIMIT=5)
                dados_tratados_assets = tratar_dados_assets(dados_assets_json)
                inserir_ou_atualizar_dados(conn, "assets", dados_tratados_assets)

                # 4. Fecha a conexão com o banco de dados
                conn.close()
                
                # Pausa a execução do script pelo tempo definido no .env
                print(f"\nPróxima requisição em {request_limit_minutes} minutos...\n")
                time.sleep(request_limit_seconds)

            except Exception as e:
                # Trata erros que possam ocorrer durante o loop, como problemas de conexão
                print(f"Ocorreu um erro: {e}")
                print(f"Tentando novamente em {request_limit_minutes} minutos...\n")
                time.sleep(request_limit_seconds)

    except KeyboardInterrupt:
        # Permite que o usuário interrompa o script com Ctrl+C
        print("\nProcesso interrompido pelo usuário.")
    except Exception as e:
        # Trata erros críticos que possam ocorrer antes do loop
        print(f"Ocorreu um erro crítico: {e}")