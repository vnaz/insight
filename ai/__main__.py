"""
python -m insight.ai    chat in the terminal, an empty line or Ctrl+C exits

Messages are sent to DuckDuckGo. The library uses an interface which is not
documented, so it can stop working at any time.
"""
import asyncio

from duck_ai import DuckAI, Models


async def chat():
    duck = DuckAI()
    try:
        conversation = duck.create_new_chat(Models.GPT_4_MINI)
        while message := input("You: ").strip():
            print("AI: ", end="")
            async for chunk in conversation.send(message):
                print(chunk, end="", flush=True)
            print("\n")
    finally:
        await duck.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(chat())
    except (EOFError, KeyboardInterrupt):
        print()
    except KeyError as e:
        print("\nduck.ai did not answer as the library expects (no %s header)" % e)
