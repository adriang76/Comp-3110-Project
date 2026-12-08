class Solution {
public:
    int minCostClimbingStairs(vector<int>& cost) {
        vector<int> dp;
        dp.push_back(cost[0]);
        dp.push_back(cost[1]);
        for (int i = 2; i < cost.size(); i++){
            if(dp[i-2] <= dp[i-1]){
                dp.push_back(dp[i-2] + cost[i]);
            }
            else{
                dp.push_back(dp[i-1] + cost[i]);
            }
        }
        if(dp[dp.size()-1] < dp[dp.size()-2]){
            return dp[dp.size()-1];
        }
        else{
            return dp[dp.size()-2];
        }   
    }
};
