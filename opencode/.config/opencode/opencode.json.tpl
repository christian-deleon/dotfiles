{
  "$schema": "https://opencode.ai/config.json",
  "autoupdate": false,
  "plugins": [
    {
      "package": "./plugins/model-allowlist",
      "options": {
        "amazon-bedrock": [
          "deleon-grok-4.7",
          "deleon-claude-sonnet-5.5",
          "deleon-claude-opus-5.5",
          "deleon-claude-haiku-5.5"
        ]
      }
    }
  ],
  "provider": {
    "amazon-bedrock": {
      "options": {
        "region": "us-east-1"
      },
      "models": {
        "deleon-grok-4.7": {
          "id": "arn:aws:bedrock:us-east-1:{env:BEDROCK_AWS_ACCOUNT_ID}:inference-profile/us.xai.grok-4.7",
          "name": "deleon-grok-4.7",
          "cost": { "input": 2.2, "output": 6.6, "cache_read": 0.55, "cache_write": 0 },
          "limit": { "context": 200000, "output": 32000 },
          "variants": {
            "low": {
              "reasoningConfig": {
                "type": "enabled",
                "maxReasoningEffort": "low"
              }
            },
            "medium": {
              "reasoningConfig": {
                "type": "enabled",
                "maxReasoningEffort": "medium"
              }
            },
            "high": {
              "reasoningConfig": {
                "type": "enabled",
                "maxReasoningEffort": "high"
              }
            },
            "xhigh": {
              "reasoningConfig": {
                "type": "enabled",
                "maxReasoningEffort": "xhigh"
              }
            }
          }
        },
        "deleon-claude-haiku-5.5": {
          "id": "arn:aws:bedrock:us-east-1:{env:BEDROCK_AWS_ACCOUNT_ID}:inference-profile/global.anthropic.claude-haiku-5-5",
          "name": "deleon-claude-haiku-5.5",
          "cost": { "input": 0.1, "output": 0.5, "cache_read": 0.01, "cache_write": 0.125 },
          "limit": { "context": 200000, "output": 32000 }
        },
        "deleon-claude-sonnet-5.5": {
          "id": "arn:aws:bedrock:us-east-1:{env:BEDROCK_AWS_ACCOUNT_ID}:inference-profile/global.anthropic.claude-sonnet-5-5",
          "name": "deleon-claude-sonnet-5.5",
          "cost": { "input": 2, "output": 10, "cache_read": 0.1, "cache_write": 2.5 },
          "limit": { "context": 1000000, "input": 200000, "output": 64000 },
          "variants": {
            "low": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "low"
                }
              }
            },
            "medium": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "medium"
                }
              }
            },
            "high": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "high"
                }
              }
            },
            "xhigh": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "xhigh"
                }
              }
            },
            "max": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "max"
                }
              }
            }
          }
        },
        "deleon-claude-opus-5.5": {
          "id": "arn:aws:bedrock:us-east-1:{env:BEDROCK_AWS_ACCOUNT_ID}:inference-profile/us.anthropic.claude-opus-5-5",
          "name": "deleon-claude-opus-5.5",
          "cost": { "input": 4.4, "output": 22, "cache_read": 0.22, "cache_write": 5.5 },
          "limit": { "context": 1000000, "input": 200000, "output": 64000 },
          "variants": {
            "low": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "low"
                }
              }
            },
            "medium": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "medium"
                }
              }
            },
            "high": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "high"
                }
              }
            },
            "xhigh": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "xhigh"
                }
              }
            },
            "max": {
              "additionalModelRequestFields": {
                "thinking": {
                  "type": "adaptive",
                  "display": "summarized"
                },
                "output_config": {
                  "effort": "max"
                }
              }
            }
          }
        }
      }
    },
    "genai-mil": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "GenAI.mil",
      "env": ["GENAI_MIL_API_KEY"],
      "options": {
        "baseURL": "https://api.genai.mil/v1"
      },
      "models": {
        "gemini-2.5-pro": {
          "name": "Gemini 2.5 Pro"
        },
        "gemini-3.1-pro-preview": {
          "name": "Gemini 3.1 Pro Preview"
        },
        "gemini-3.5-flash": {
          "name": "Gemini 3.5 Flash"
        },
        "gemini-3.7-flash": {
          "name": "Gemini 3.7 Flash"
        },
        "gemini-3.8-flash": {
          "name": "Gemini 3.8 Flash"
        }
      }
    }
  },
  "providers": {
    "ollama": {
      "models": {
        "qwen4:35b-a3b": {
          "capabilities": {
            "reasoning": {
              "supported": true,
              "effort": ["none", "low", "medium", "high", "xhigh", "max"]
            }
          }
        }
      }
    },
    "amazon-bedrock-gov": {
      "name": "Amazon Bedrock (Gov)",
      "env": ["WORK_BEDROCK_API_KEY", "GROK_BEDROCK_API_KEY"],
      "package": "@opencode/ai/providers/openai-compatible/responses",
      "settings": {
        "baseURL": "https://bedrock-runtime.us-gov-west-1.amazonaws.com/openai/v1"
      },
      "models": {
        "work-grok-4.7": {
          "modelID": "us-gov.xai.grok-4.7",
          "name": "work-grok-4.7",
          "cost": { "input": 2.64, "output": 7.92, "cache": { "read": 0.66 } },
          "limit": { "context": 500000, "input": 200000, "output": 32000 },
          "variants": [
            {
              "id": "low",
              "settings": {
                "reasoningEffort": "low",
                "reasoningSummary": "auto",
                "include": ["reasoning.encrypted_content"]
              }
            },
            {
              "id": "medium",
              "settings": {
                "reasoningEffort": "medium",
                "reasoningSummary": "auto",
                "include": ["reasoning.encrypted_content"]
              }
            },
            {
              "id": "high",
              "settings": {
                "reasoningEffort": "high",
                "reasoningSummary": "auto",
                "include": ["reasoning.encrypted_content"]
              }
            },
            {
              "id": "xhigh",
              "settings": {
                "reasoningEffort": "xhigh",
                "reasoningSummary": "auto",
                "include": ["reasoning.encrypted_content"]
              }
            }
          ]
        }
      }
    }
  },
  "compaction": { "buffer": "5%" },
  "permissions": [
    { "action": "atlassian_*", "resource": "*", "effect": "ask" },
    { "action": "atlassian_jira_get_*", "resource": "*", "effect": "allow" },
    { "action": "atlassian_jira_search*", "resource": "*", "effect": "allow" },
    { "action": "atlassian_jira_batch_get_*", "resource": "*", "effect": "allow" },
    { "action": "atlassian_jira_download_*", "resource": "*", "effect": "allow" },
    { "action": "atlassian_confluence_get_*", "resource": "*", "effect": "allow" },
    { "action": "atlassian_confluence_search*", "resource": "*", "effect": "allow" },
    { "action": "atlassian_confluence_list_*", "resource": "*", "effect": "allow" },
    { "action": "atlassian_confluence_check_*", "resource": "*", "effect": "allow" },
    { "action": "atlassian_confluence_download_*", "resource": "*", "effect": "allow" }
  ],
  "instructions": []
}
