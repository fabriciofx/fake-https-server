# Passos para Criar um Servidor HTTPS com Certificado Autoassinado e CA Própria

1. **Criar uma Autoridade Certificadora (CA)**

2. **Gerar um Certificado de Servidor e Assiná-lo com a CA**

3. **Criar um Servidor HTTPS em Python 3.11+**

4. **Testar a Conexão com o Servidor**

## Passo 1: Criar uma CA Própria

Antes de emitir certificados para o servidor, precisamos criar uma
**CA (Autoridade Certificadora)**.

### 1.1 Criar um arquivo de configuração `openssl.cnf`

```conf
[ ca ]
default_ca = my_ca

[ my_ca ]
dir               = .
certs             = $dir/certs
new_certs_dir     = $dir/newcerts
database          = $dir/index.txt
serial            = $dir/serial
default_md        = sha384
policy            = policy_any
email_in_dn       = no
copy_extensions   = copy

[ policy_any ]
countryName       = optional
stateOrProvinceName = optional
localityName      = optional
organizationName  = optional
organizationalUnitName = optional
commonName        = supplied
emailAddress      = optional

[ req ]
default_md         = sha384
distinguished_name = req_distinguished_name
x509_extensions    = v3_ca

[ req_distinguished_name ]
countryName         = Country Name (2 letter code)
stateOrProvinceName = State or Province Name (full name)
localityName        = Locality Name (eg, city)
organizationName    = Organization Name (eg, company)
commonName          = Common Name (e.g. server FQDN or YOUR name)

[ v3_ca ]
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid:always,issuer
basicConstraints = critical, CA:TRUE, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
nameConstraints = critical, \
    permitted;DNS:localhost, \
    permitted;IP:127.0.0.1/255.255.255.255, \
    permitted;IP:::1/ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff

[ v3_server ]
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid:always,issuer
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = DNS:localhost, IP:127.0.0.1, IP:::1
```

- A seção **`v3_ca`** define as extensões do certificado da CA:
  - **`pathlen:0`** impede que a CA crie CAs intermediárias.
  - **`nameConstraints`** restringe a CA a emitir certificados apenas para
    `localhost`, `127.0.0.1` e `::1`. Assim, mesmo que a `ca.key` vaze, ela
    não pode ser usada para falsificar outros sites, o que torna seguro
    instalar a `ca.crt` no sistema (veja o Passo 4).
- A seção **`v3_server`** define as extensões do certificado do servidor.
- O **`subjectAltName`** (SAN) lista os nomes de host e IPs para os quais o
  certificado é válido. Clientes modernos (navegadores e Python compilado com
  OpenSSL 4+) ignoram o **Common Name (CN)** e validam o host apenas pelo
  SAN. Sem ele, a conexão falha com o erro
  `Hostname mismatch, certificate is not valid for 'localhost'`.
- O **`keyUsage`** do servidor contém apenas `digitalSignature`, que é tudo
  o que o TLS 1.3 precisa.
- Ajuste o `subjectAltName` (e o `nameConstraints` da CA) se o servidor for
  acessado por outro nome ou IP.

### 1.2 Criar a chave privada da CA

```bash
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 \
    | openssl pkcs8 -topk8 -v2 aes-256-cbc -iter 600000 -out ca.key
```

- Gera uma chave **ECDSA P-384** (192 bits de segurança) e a salva em
  **`ca.key`** cifrada com **AES-256**.
- A senha é derivada com **PBKDF2** usando **600.000 iterações**, o mínimo
  recomendado pela OWASP, o que dificulta ataques de força bruta. Use uma
  senha forte.
- A chave nunca é gravada em disco sem cifragem.

### 1.3 Criar um certificado para a CA

```bash
openssl req -new -x509 -key ca.key -sha384 -days 1825 -out ca.crt \
    -config openssl.cnf
```

- Esse comando gera um certificado autoassinado para a CA (**`ca.crt`**),
  assinado com **ECDSA e SHA-384**, válido por **5 anos (1825 dias)**.

### 1.4 Verificar se a extensão `keyUsage` está presente

```bash
openssl x509 -in ca.crt -text -noout | grep -A1 "Key Usage"
```

Se estiver correto, a saída incluirá:

```bash
X509v3 Key Usage: critical
Key Cert Sign, CRL Sign
```

---

## Passo 2: Criar um Certificado para o Servidor

Agora, vamos gerar um certificado para o servidor e assiná-lo com a CA.

### 2.1 Criar a chave privada do servidor

```bash
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 -out server.key
```

- Gera uma chave **ECDSA P-384** em **`server.key`**, sem senha, para que o
  servidor possa carregá-la sem interação.

### 2.2 Criar um CSR (Certificate Signing Request) para o servidor

```bash
openssl req -new -key server.key -out server.csr
```

- Durante esse processo, o OpenSSL pedirá informações como o
**Common Name (CN)**.
- O **CN** deve ser o nome do host que você usará para acessar o servidor
(exemplo: `localhost`).

### 2.3 Assinar o CSR com a CA

```bash
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
    -out server.crt -days 825 -sha384 \
    -extfile openssl.cnf -extensions v3_server
```

- Isso gera o certificado assinado pela CA: **`server.crt`**, válido por
  **825 dias**, o máximo aceito pelos sistemas da Apple (macOS, iOS, Safari)
  para certificados emitidos por CAs privadas.
- As opções **`-extfile openssl.cnf -extensions v3_server`** adicionam ao
  certificado as extensões da seção `v3_server`, incluindo o `subjectAltName`.

### 2.4 Verificar se o `subjectAltName` está presente

```bash
openssl x509 -in server.crt -noout -ext subjectAltName
```

Se estiver correto, a saída incluirá:

```bash
X509v3 Subject Alternative Name:
    DNS:localhost, IP Address:127.0.0.1, IP Address:0:0:0:0:0:0:0:1
```

### 2.5 Verificar se o Certificado do Servidor foi Assinado pelo CA

Verifique a assinatura do certificado do servidor com o seguinte comando:

```bash
openssl verify -CAfile ca.crt server.crt
```

Se o comando não retornar **"OK"**, gere um novo certificado para o servidor e
assine com a CA.

---

## Passo 3: Criar um Servidor HTTPS em Python 3.11+

Agora que temos os certificados, podemos criar um **servidor HTTPS**.

### Código do Servidor HTTPS

```python
import http.server
import ssl

# Configuração do servidor, porta 4443
server_address = ('0.0.0.0', 4443)
# Manipulador padrão para servir arquivos
handler = http.server.SimpleHTTPRequestHandler

# Criar o servidor HTTP
httpd = http.server.HTTPServer(server_address, handler)

# Criar contexto SSL com os certificados gerados
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(certfile="server.crt", keyfile="server.key")
# Opcional, se quiser validar clientes
context.load_verify_locations("ca.crt")

# Associar o contexto SSL ao socket do servidor
httpd.socket = context.wrap_socket(httpd.socket, server_side=True)

print("Servidor HTTPS rodando em https://localhost:4443")
httpd.serve_forever()
```

- Esse código cria um **servidor HTTPS** escutando na porta **`4443`**.
- Ele utiliza os arquivos **`server.key`** (chave privada) e **`server.crt`**
  (certificado assinado pela CA).
- O servidor usa `SimpleHTTPRequestHandler` para servir arquivos do diretório
  atual.

---

## Passo 4: Testar a Conexão

### Testar no Navegador

Abra no navegador:

```bash
https://localhost:4443
```

- **Se o navegador mostrar um aviso de "Conexão não segura"**, isso acontece
porque a CA não é reconhecida. Você pode adicionar o arquivo **`ca.crt`** ao
sistema para resolver isso.
- Graças ao **`nameConstraints`** (Passo 1.1), a CA instalada só é aceita para
  `localhost`, `127.0.0.1` e `::1`, e não pode ser usada para falsificar
  outros sites.

### Testar com `curl`

Para ignorar a verificação SSL:

```bash
curl -k https://localhost:4443
```

Ou, para validar a CA:

```bash
curl --cacert ca.crt https://localhost:4443
```

### Testar com `requests` no Python

Crie um cliente Python para se conectar ao servidor:

```python
import requests

response = requests.get("https://localhost:4443", verify="ca.crt")
print(response.text)
```

Se quiser ignorar a verificação SSL (para testes apenas):

```python
response = requests.get("https://localhost:4443", verify=False)
```

### Testar com `http.client` no Python

Crie um cliente Python para se conectar ao servidor:

```python
import http.client
import ssl

# Criar um contexto SSL confiando na CA personalizada
context = ssl.create_default_context(cafile="ca.crt")

# Criar a conexão HTTPS
conn = http.client.HTTPSConnection("localhost", 4443, context=context)

# Fazer uma requisição
conn.request("GET", "/")
response = conn.getresponse()

# Exibir a resposta
print("Status:", response.status)
print("Resposta:", response.read().decode())

conn.close()
```

## Resumo

1. **Criamos uma CA própria** (`ca.key`, `ca.crt`).

2. **Geramos um certificado de servidor assinado pela CA**
(`server.key`, `server.crt`).

3. **Criamos um servidor HTTPS em Python 3.11+**.

4. **Testamos a conexão usando navegador, `curl` e `requests`**.

Agora você tem um **servidor HTTPS seguro com certificado autoassinado e uma
CA própria**!
