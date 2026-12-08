name: Mirage Sort Level Agents

on:
  workflow_dispatch:
    inputs:
      start_level:
        description: 'Başlangıç Seviyesi'
        required: true
        default: '21'
      count:
        description: 'Üretilecek Bölüm Sayısı'
        required: true
        default: '10'

jobs:
  generate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - name: Run 3-Agent Level Pipeline
        run: |
          python3 mirage_level_agents.py \
            --start ${{ github.event.inputs.start_level }} \
            --count ${{ github.event.inputs.count }} \
            --out levels_generated.json
      - name: Upload Generated Levels JSON
        uses: actions/upload-artifact@v4
        with:
          name: mirage-sort-levels
          path: levels_generated.json
