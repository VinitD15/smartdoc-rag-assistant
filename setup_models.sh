#!/bin/bash

echo "========================================"
echo "🚀 Ollama Model Setup"
echo "========================================"

echo "⏳ Waiting for Ollama to start..."
sleep 10

if ! curl -s http://localhost:11434/api/tags > /dev/null; then
    echo "❌ Ollama is not running!"
    echo "Start it with: docker-compose up -d ollama"
    exit 1
fi

echo "✅ Ollama is running!"

echo ""
echo "📥 Pulling models (this may take a while)..."
echo ""

echo "1️⃣ Pulling qwen2.5:3b..."
docker exec ollama-server ollama pull qwen2.5:3b

echo "2️⃣ Pulling mistral:7b..."
docker exec ollama-server ollama pull mistral:7b

echo "3️⃣ Pulling llava-phi3..."
docker exec ollama-server ollama pull llava-phi3

echo "4️⃣ Pulling codellama:7b..."
docker exec ollama-server ollama pull codellama:7b

echo ""
echo "✅ All models pulled successfully!"

echo ""
echo "📋 Installed models:"
docker exec ollama-server ollama list

echo "🎉 Setup complete!"
