import importlib

try:
    import google_adk
    print("Found google_adk")
    print(dir(google_adk))
    if hasattr(google_adk, 'Agent'):
        print("Agent details:", dir(google_adk.Agent))
except ImportError:
    pass

try:
    from google import genai
    print("Found google.genai")
except ImportError:
    pass
