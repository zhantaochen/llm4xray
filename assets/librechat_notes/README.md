# Some Configuration Notes for Docker LibreChat.


- Check Docker logs:
`sudo docker compose logs -f api | grep -i mcp`

- Check if Ollama is running
`curl http://localhost:11434/api/version`

- Check available models
`curl http://localhost:11434/api/tags`

- Verify Ollama is listening on all interfaces (should show TCP *:11434)
`sudo lsof -i :11434`

- Reload systemd after changing Ollama config
    ```
    sudo systemctl daemon-reload
    sudo systemctl restart ollama
    ```

- Restart LibreChat containers
    ```
    docker compose down
    docker compose up -d
    ```

- Find container name
`docker ps | grep librechat`

- Test connection from container to host
`docker exec -it LibreChat curl http://host.docker.internal:11434/api/version`

## MCP

Inside the `docker-compose.override.yml`
```
services:
  api:
    extra_hosts:
      - "host.docker.internal:host-gateway"
    volumes:
      - ./librechat.yaml:/app/librechat.yaml
      - /home/zhantao/Dropbox/SLAC/research:/opt/research
      - /home/zhantao/.conda/envs/llm4xray:/opt/conda/envs/llm4xray
```

Inside the `librechat.yaml`
```
mcpServers:
  xray_agent:
    type: sse
    url: http://host.docker.internal:3001/sse
```

## Ollama
Make ollama listen beyond localhost: `sudo systemctl edit ollama.service`
```
[Service]
Environment="OLLAMA_HOST=0.0.0.0:11434"
Environment="OLLAMA_IPV6=false"
```

Inside the `.env`
```
#=====================================================#
#                    Ollama                           #
#=====================================================#

OLLAMA_API_BASE_URL=http://host.docker.internal:11434/v1
OLLAMA_API_KEY=
OLLAMA_MODELS=qwen2.5
```

Inside the `librechat.yaml`
```
custom:
    - name: "Ollama"
        apiKey: "ollama"
        # use 'host.docker.internal' instead of localhost if running LibreChat in a docker container
        baseURL: "http://host.docker.internal:11434/v1/chat/completions" 
        models:
        default: [
            "qwen2.5"
            ]
        # fetching list of models is supported but the `name` field must start
        # with `ollama` (case-insensitive), as it does in this example.
        fetch: true
        titleConvo: true
        titleModel: "current_model"
        summarize: false
        summaryModel: "current_model"
        forcePrompt: false
        modelDisplayLabel: "Ollama"
```