# Steps to Create an HTTPS Server with a Self-Signed Certificate and Your Own CA

1. **Create a Certificate Authority (CA)**

2. **Generate a Server Certificate and Sign It with the CA**

3. **Create an HTTPS Server in Python 3.11+**

4. **Test the Connection to the Server**

## Step 1: Create Your Own CA

Before issuing certificates for the server, we need to create a
**CA (Certificate Authority)**.

### 1.1 Create an `openssl.cnf` configuration file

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

- The **`v3_ca`** section defines the extensions of the CA certificate:
  - **`pathlen:0`** prevents the CA from creating intermediate CAs.
  - **`nameConstraints`** restricts the CA to issuing certificates only for
    `localhost`, `127.0.0.1` and `::1`. This way, even if `ca.key` leaks, it
    cannot be used to impersonate other sites, which makes it safe to install
    `ca.crt` on your system (see Step 4).
- The **`v3_server`** section defines the extensions of the server certificate.
- The **`subjectAltName`** (SAN) lists the host names and IPs for which the
  certificate is valid. Modern clients (browsers and Python built with
  OpenSSL 4+) ignore the **Common Name (CN)** and validate the host only
  through the SAN.
  Without it, the connection fails with the error
  `Hostname mismatch, certificate is not valid for 'localhost'`.
- The server **`keyUsage`** contains only `digitalSignature`, which is all
  TLS 1.3 needs.
- Adjust the `subjectAltName` (and the CA `nameConstraints`) if the server is
  accessed by another name or IP.

### 1.2 Create the CA private key

```bash
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 \
    | openssl pkcs8 -topk8 -v2 aes-256-cbc -iter 600000 -out ca.key
```

- Generates an **ECDSA P-384** key (192 bits of security) and saves it to
  **`ca.key`** encrypted with **AES-256**.
- The password is derived with **PBKDF2** using **600,000 iterations**, the
  minimum recommended by OWASP, which makes brute-force attacks harder. Use a
  strong password.
- The key is never written to disk unencrypted.

### 1.3 Create a certificate for the CA

```bash
openssl req -new -x509 -key ca.key -sha384 -days 1825 -out ca.crt \
    -config openssl.cnf
```

- This command generates a self-signed certificate for the CA (**`ca.crt`**),
  signed with **ECDSA and SHA-384**, valid for **5 years (1825 days)**.

### 1.4 Check that the `keyUsage` extension is present

```bash
openssl x509 -in ca.crt -text -noout | grep -A1 "Key Usage"
```

If it is correct, the output will include:

```bash
X509v3 Key Usage: critical
Key Cert Sign, CRL Sign
```

---

## Step 2: Create a Certificate for the Server

Now, let's generate a certificate for the server and sign it with the CA.

### 2.1 Create the server private key

```bash
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 -out server.key
```

- Generates an **ECDSA P-384** key in **`server.key`**, without a password, so
  that the server can load it without interaction.

### 2.2 Create a CSR (Certificate Signing Request) for the server

```bash
openssl req -new -key server.key -out server.csr
```

- During this process, OpenSSL will ask for information such as the
**Common Name (CN)**.
- The **CN** must be the host name you will use to access the server
(example: `localhost`).

### 2.3 Sign the CSR with the CA

```bash
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
    -out server.crt -days 825 -sha384 \
    -extfile openssl.cnf -extensions v3_server
```

- This generates the certificate signed by the CA: **`server.crt`**, valid for
  **825 days**, the maximum accepted by Apple systems (macOS, iOS, Safari) for
  certificates issued by private CAs.
- The **`-extfile openssl.cnf -extensions v3_server`** options add the
  extensions of the `v3_server` section to the certificate, including the
  `subjectAltName`.

### 2.4 Check that the `subjectAltName` is present

```bash
openssl x509 -in server.crt -noout -ext subjectAltName
```

If it is correct, the output will include:

```bash
X509v3 Subject Alternative Name:
    DNS:localhost, IP Address:127.0.0.1, IP Address:0:0:0:0:0:0:0:1
```

### 2.5 Check that the Server Certificate Was Signed by the CA

Verify the signature of the server certificate with the following command:

```bash
openssl verify -CAfile ca.crt server.crt
```

If the command does not return **"OK"**, generate a new certificate for the
server and sign it with the CA.

---

## Step 3: Create an HTTPS Server in Python 3.11+

Now that we have the certificates, we can create an **HTTPS server**.

### HTTPS Server Code

```python
import http.server
import ssl

# Server configuration, port 4443
server_address = ('0.0.0.0', 4443)
# Default handler to serve files
handler = http.server.SimpleHTTPRequestHandler

# Create the HTTP server
httpd = http.server.HTTPServer(server_address, handler)

# Create an SSL context with the generated certificates
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(certfile="server.crt", keyfile="server.key")
# Optional, if you want to validate clients
context.load_verify_locations("ca.crt")

# Bind the SSL context to the server socket
httpd.socket = context.wrap_socket(httpd.socket, server_side=True)

print("HTTPS server running at https://localhost:4443")
httpd.serve_forever()
```

- This code creates an **HTTPS server** listening on port **`4443`**.
- It uses the files **`server.key`** (private key) and **`server.crt`**
  (certificate signed by the CA).
- The server uses `SimpleHTTPRequestHandler` to serve files from the current
  directory.

---

## Step 4: Test the Connection

### Test in the Browser

Open in the browser:

```bash
https://localhost:4443
```

- **If the browser shows a "Connection not secure" warning**, it happens
because the CA is not recognized. You can add the **`ca.crt`** file to your
system to fix it.
- Thanks to **`nameConstraints`** (Step 1.1), the installed CA is only accepted
  for `localhost`, `127.0.0.1` and `::1`, and cannot be used to impersonate
  other sites.

### Test with `curl`

To skip SSL verification:

```bash
curl -k https://localhost:4443
```

Or, to validate the CA:

```bash
curl --cacert ca.crt https://localhost:4443
```

### Test with `requests` in Python

Create a Python client to connect to the server:

```python
import requests

response = requests.get("https://localhost:4443", verify="ca.crt")
print(response.text)
```

If you want to skip SSL verification (for testing only):

```python
response = requests.get("https://localhost:4443", verify=False)
```

### Test with `http.client` in Python

Create a Python client to connect to the server:

```python
import http.client
import ssl

# Create an SSL context trusting the custom CA
context = ssl.create_default_context(cafile="ca.crt")

# Create the HTTPS connection
conn = http.client.HTTPSConnection("localhost", 4443, context=context)

# Make a request
conn.request("GET", "/")
response = conn.getresponse()

# Show the response
print("Status:", response.status)
print("Response:", response.read().decode())

conn.close()
```

## Summary

1. **We created our own CA** (`ca.key`, `ca.crt`).

2. **We generated a server certificate signed by the CA**
(`server.key`, `server.crt`).

3. **We created an HTTPS server in Python 3.11+**.

4. **We tested the connection using a browser, `curl` and `requests`**.

You now have a **secure HTTPS server with a self-signed certificate and your
own CA**!
