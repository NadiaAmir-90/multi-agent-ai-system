import asyncio
from app.workflows.manager import manager_agent

async def main():
    print("Enter business information:")

    user_lines = []
    while True:
        line = input()
        if line.strip().upper() == "END":
            break
        user_lines.append(line)

    business_information = "\n".join(user_lines)
    results = await manager_agent(business_information)
    
    for agent_name, report in results.items():

        print(f"\n{'=' * 50}")
        print(agent_name.upper())
        print("=" * 50)
        print(report.model_dump_json(indent=2))

if __name__ == "__main__":
    asyncio.run(main())