import matplotlib.pyplot as plt
import matplotlib.patches as patches

def generate_architecture():
    # Setup High-DPI Canvas
    fig, ax = plt.subplots(figsize=(19, 11), dpi=300)
    ax.set_xlim(0, 19)
    ax.set_ylim(0, 11)
    ax.axis('off')
    fig.patch.set_facecolor('#0B0F19')  # Modern Dark Background

    # Title & Subtitle
    ax.text(9.5, 10.4, "Enterprise Multi-Agent Corrective RAG (CRAG) Architecture", 
            ha='center', va='center', color='#FFFFFF', fontsize=22, fontweight='bold', fontfamily='sans-serif')
    ax.text(9.5, 10.0, "StateGraph Orchestration • Hybrid Sparse-Dense Retrieval • Factual Grounding", 
            ha='center', va='center', color='#94A3B8', fontsize=12, fontfamily='sans-serif')

    # Helper function for smooth rounded cards
    def draw_card(x, y, w, h, bg, border, title, subtitle=None, title_color='#FFFFFF'):
        rect = patches.FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.08,rounding_size=0.18",
            linewidth=1.8, edgecolor=border, facecolor=bg
        )
        ax.add_patch(rect)
        if subtitle:
            ax.text(x + w/2, y + h/2 + 0.18, title, ha='center', va='center', 
                    color=title_color, fontsize=12, fontweight='bold')
            ax.text(x + w/2, y + h/2 - 0.18, subtitle, ha='center', va='center', 
                    color='#94A3B8', fontsize=9.5)
        else:
            ax.text(x + w/2, y + h/2, title, ha='center', va='center', 
                    color=title_color, fontsize=12, fontweight='bold')

    # Helper function for directional arrows
    def draw_arrow(x1, y1, x2, y2, color='#38BDF8', style='->', lw=2.0, rad=0.0):
        connection = f"arc3,rad={rad}" if rad != 0.0 else "arc3,rad=0.0"
        ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle=style, color=color, lw=lw, 
                                   shrinkA=5, shrinkB=5, connectionstyle=connection))

    # --- 1. User & Client Presentation Layer ---
    draw_card(0.8, 6.2, 2.2, 1.8, '#1E293B', '#38BDF8', 'User Client', 'Web Browser / SSE Stream')
    draw_card(3.8, 6.2, 2.4, 1.8, '#1E293B', '#38BDF8', 'Next.js 14 UI', 'React / Tailwind / Visualizer')

    draw_arrow(3.0, 7.1, 3.8, 7.1)
    draw_arrow(3.8, 6.7, 3.0, 6.7, color='#94A3B8', style='<-')

    # --- 2. FastAPI Gateway Layer ---
    draw_card(6.9, 6.2, 2.4, 1.8, '#1E293B', '#10B981', 'FastAPI Server', 'Async REST / Uvicorn :8000')

    draw_arrow(6.2, 7.1, 6.9, 7.1)
    draw_arrow(6.9, 6.7, 6.2, 6.7, color='#94A3B8', style='<-')

    # --- 3. LangGraph Orchestrator (Big Container) ---
    graph_box = patches.FancyBboxPatch(
        (10.0, 3.6), 8.3, 5.8,
        boxstyle="round,pad=0.15,rounding_size=0.25",
        linewidth=2.2, edgecolor='#6366F1', facecolor='#111827'
    )
    ax.add_patch(graph_box)
    ax.text(14.15, 9.15, "LangGraph Agentic Workflow Engine (StateGraph)", 
            ha='center', va='center', color='#A5B4FC', fontsize=13, fontweight='bold')

    # Connect Gateway to Workflow
    draw_arrow(9.3, 7.1, 10.6, 8.2, lw=2.2)

    # StateGraph Nodes
    draw_card(10.6, 7.4, 2.1, 1.2, '#1F2937', '#6366F1', '1. Analyzer', 'Intent Classification')
    draw_card(13.1, 7.4, 2.1, 1.2, '#1F2937', '#6366F1', '2. Retriever', 'Hybrid + Re-ranking')
    draw_card(15.6, 7.4, 2.1, 1.2, '#1F2937', '#6366F1', '3. Grader', 'Relevance Scoring')

    draw_card(15.6, 4.4, 2.1, 1.2, '#1F2937', '#F59E0B', '4. Rewriter', 'Corrective Query Loop')
    draw_card(13.1, 5.6, 2.1, 1.2, '#1F2937', '#10B981', '5. Generator', 'Cited Answer Synth')
    draw_card(10.6, 5.6, 2.1, 1.2, '#1F2937', '#10B981', '6. Verifier', 'Faithfulness Audit')

    draw_card(10.6, 4.1, 4.6, 1.0, '#1F2937', '#06B6D4', '7. Citation Checker', 'Payload & Page Validation')

    # Graph Edges & Corrective Routing
    draw_arrow(12.7, 8.0, 13.1, 8.0)
    draw_arrow(15.2, 8.0, 15.6, 8.0)

    # Grader branch: Good -> Generator, Poor -> Rewriter
    draw_arrow(16.6, 7.4, 16.6, 5.6, color='#EF4444')
    ax.text(17.25, 6.5, "Insufficient\n(POOR)", ha='center', va='center', color='#F87171', fontsize=8.5)

    draw_arrow(16.0, 7.4, 14.8, 6.8, color='#10B981')
    ax.text(15.0, 7.2, "Relevant", ha='center', va='center', color='#34D399', fontsize=8.5)

    # Rewriter back to Retriever (CRAG Loop)
    draw_arrow(16.6, 4.4, 14.2, 7.4, color='#F59E0B', rad=0.25)
    ax.text(17.5, 4.0, "Rewrite & Retry", ha='center', va='center', color='#FBBF24', fontsize=8.5)

    # Generator -> Verifier -> Citation Checker
    draw_arrow(13.1, 6.2, 12.7, 6.2)
    draw_arrow(11.6, 5.6, 11.6, 5.1)

    # Return stream from Citation Checker to FastAPI
    draw_arrow(10.6, 4.6, 8.1, 6.2, color='#06B6D4', rad=-0.15)
    ax.text(9.1, 5.0, "Verified Stream", ha='center', va='center', color='#38BDF8', fontsize=9.0)

    # --- 4. Models & Inference Layer ---
    draw_card(10.0, 1.5, 3.8, 1.4, '#1E1B4B', '#818CF8', 'Google Gemini 3.6 Flash', 'Analyzer / Grader / Generator / Verifier')
    draw_card(14.5, 1.5, 3.8, 1.4, '#1E1B4B', '#818CF8', 'HuggingFace BGE-Small', 'Local Dense Vector Embeddings (384-d)')

    draw_arrow(11.9, 3.6, 11.9, 2.9, color='#818CF8')
    draw_arrow(16.4, 3.6, 16.4, 2.9, color='#818CF8')

    # --- 5. Persistence & Data Storage Layer ---
    draw_card(0.8, 1.5, 2.4, 1.4, '#1E293B', '#EC4899', 'Qdrant Vector DB', 'Dense Vectors + Cosine Search')
    draw_card(3.8, 1.5, 2.4, 1.4, '#1E293B', '#3B82F6', 'PostgreSQL / SQLite', 'Metadata, Chunks, Chat Sessions')
    draw_card(6.8, 1.5, 2.4, 1.4, '#1E293B', '#EF4444', 'Redis Cache', 'State Store & Session Cache')

    # Connect FastAPI to Databases
    draw_arrow(7.5, 6.2, 2.0, 2.9, color='#EC4899', rad=-0.1)
    draw_arrow(7.8, 6.2, 5.0, 2.9, color='#3B82F6')
    draw_arrow(8.1, 6.2, 8.0, 2.9, color='#EF4444')

    # Connect Retriever to Qdrant
    draw_arrow(13.5, 7.4, 2.5, 2.9, color='#EC4899', rad=-0.3, style='<->')

    # Output file
    output_path = "architecture.png"
    plt.savefig(output_path, dpi=300, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print(f"High-resolution architecture diagram created successfully: {output_path}")

if __name__ == "__main__":
    generate_architecture()