# Kakegurui RPG - Site de Economia

Sistema web para RPG estilo Kakegurui com:
- Login e cadastro
- Ranking por fichas
- Painel admin
- Adicionar/remover fichas
- Histórico de movimentações
- Sistema de apostas entre jogadores
- Jogador escolhe adversário, valor e crupiê online
- Crupiê aprova a aposta e escolhe o vencedor
- Fichas só são transferidas depois da aprovação do crupiê

## Contas padrão

Ao rodar pela primeira vez:

Admin:
- usuário: admin
- senha: admin123

Crupiê:
- usuário: crupie
- senha: crupie123

Jogadores:
- podem se cadastrar normalmente.

## Railway

1. Envie todos os arquivos para um repositório no GitHub.
2. No Railway, crie um projeto a partir desse repositório.
3. Adicione a variável de ambiente:

SECRET_KEY=sua_chave_secreta_aqui

4. Deploy.

## Rodar localmente

pip install -r requirements.txt
python app.py

Acesse:
http://127.0.0.1:5000
