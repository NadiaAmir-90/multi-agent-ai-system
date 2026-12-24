# Multi-Agent Website Builder Architecture

```mermaid
flowchart TD
    Manager["Manager Agent"]

    subgraph Analysis["Analysis Loop"]
        Niche["Niche Analysis Agent"]
        Audience["Audience Agent"]
        Competitor["Competitor Agent"]
        SEO["SEO Agent"]
        Brand["Brand Guidelines Agent"]

        Niche --> Audience
        Niche --> Competitor
        Niche --> SEO
        Audience --> Brand
        Competitor --> Brand
        SEO --> Brand
    end

    subgraph Editing["Edit Agents"]
        Edit["Edit Agent"]
        Edit --> ContentEdit["Content Edit Agent"]
        Edit --> DesignEdit["Design Edit Agent"]
    end

    subgraph Execution["Execution Loop"]
        Wireframe["Wireframe Agent"]
        Website["Website Generation Agent"]
        Wireframe --> Website
        Website --> Image["Image Agent"]
        Website --> Design["Design Agent"]
        Website --> Content["Content Agent"]
        Website --> QA["QA Agent"]
        QA --> Wireframe
    end

    Manager --> Niche
    Manager --> Edit
    Brand -->|HITL feedback| Manager
    Brand -->|HITL approval| Wireframe
```
